from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentMessage, AgentOutput, AgentSharedState
from app.models import SupplyItem, Warehouse, WarehouseInventory


async def execute_supply_agent(db: AsyncSession, state: AgentSharedState) -> AgentOutput:
    """Supply Agent: checks warehouse inventory, net unreserved stock, and matches against Demand Agent needs."""
    warehouses = (await db.execute(select(Warehouse).where(Warehouse.status != "offline"))).scalars().all()
    invs = (await db.execute(select(WarehouseInventory))).scalars().all()
    items = (await db.execute(select(SupplyItem))).scalars().all()

    wh_map = {w.id: w for w in warehouses}
    item_map = {i.id: i for i in items}

    net_by_item: dict[int, int] = {}
    warehouse_summaries: list[dict] = []
    low_stock_alerts: list[str] = []

    for w in warehouses:
        w_invs = [x for x in invs if x.warehouse_id == w.id]
        w_net = sum(max(0, x.quantity_available - x.quantity_reserved) for x in w_invs)
        warehouse_summaries.append(
            {
                "warehouse_id": w.id,
                "code": w.code,
                "name": w.name,
                "status": w.status,
                "net_unreserved_units": w_net,
            }
        )

    for inv in invs:
        if inv.warehouse_id not in wh_map:
            continue
        net = max(0, inv.quantity_available - inv.quantity_reserved)
        net_by_item[inv.item_id] = net_by_item.get(inv.item_id, 0) + net
        if inv.quantity_available <= inv.reorder_threshold:
            it = item_map.get(inv.item_id)
            wh = wh_map[inv.warehouse_id]
            low_stock_alerts.append(f"{wh.code}: {it.name if it else inv.item_id} low ({inv.quantity_available} avail)")

    demand_items = state.demand_data.get("demand_by_item", [])
    item_coverage = []
    shortages = []
    for d in demand_items:
        iid = d["item_id"]
        avail = net_by_item.get(iid, 0)
        needed = d["total_remaining"]
        deficit = max(0, needed - avail)
        cov_pct = round(min(100.0, (avail / max(1, needed)) * 100.0), 1)
        row = {
            "item_id": iid,
            "item_name": d["item_name"],
            "requested": needed,
            "net_available": avail,
            "deficit": deficit,
            "coverage_pct": cov_pct,
        }
        item_coverage.append(row)
        if deficit > 0:
            shortages.append(row)

    total_net_stock = sum(net_by_item.values())
    findings = [
        f"Audited {len(warehouses)} operational warehouse(s) holding {total_net_stock:,} net unreserved supply units.",
        f"Evaluated coverage for {len(demand_items)} demanded SKU(s): {len(demand_items) - len(shortages)} fully covered, {len(shortages)} in deficit.",
    ]
    if low_stock_alerts:
        findings.append(f"Detected {len(low_stock_alerts)} inventory line(s) at or below reorder threshold.")

    decisions = [
        "Cleared unreserved multi-warehouse stock pools for OR-Tools allocation."
        if total_net_stock > 0
        else "Flagged zero warehouse stock availability — replenishment required.",
        "Flagged deficit items for priority allocation to P5 hospitals and cut-off camps."
        if shortages
        else "All requested quantities are 100% backed by unreserved warehouse inventory.",
    ]

    payload = {
        "operational_warehouses": len(warehouses),
        "total_net_unreserved_units": total_net_stock,
        "warehouse_summaries": warehouse_summaries,
        "item_coverage": item_coverage,
        "shortages": shortages,
        "low_stock_alerts": low_stock_alerts,
    }

    msgs = [
        AgentMessage(
            sender="Supply Agent",
            recipient="Coordinator Agent",
            message_type="analysis",
            summary=f"Inventory verified: {total_net_stock:,} net units across {len(warehouses)} depots ({len(shortages)} SKU shortage(s)).",
            payload=payload,
        )
    ]

    return AgentOutput(
        agent_name="Supply Agent",
        agent_role="Warehouse Stock & Allocation Auditor",
        status="completed",
        findings=findings,
        decisions=decisions,
        warnings=low_stock_alerts,
        data=payload,
        outgoing_messages=msgs,
    )
