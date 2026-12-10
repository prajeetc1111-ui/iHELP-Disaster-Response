import csv
import io
from typing import Any
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    DeliveryAllocation,
    DisasterScenario,
    EmergencyLocation,
    EmergencyRequest,
    LogisticsPlan,
    Personnel,
    SupplyItem,
    Vehicle,
    Warehouse,
    WarehouseInventory,
)


async def build_operational_report(db: AsyncSession, scenario_id: int) -> dict[str, Any]:
    scenario = await db.get(DisasterScenario, scenario_id)
    if not scenario:
        raise ValueError("Scenario not found")

    reqs = (
        await db.execute(select(EmergencyRequest).where(EmergencyRequest.scenario_id == scenario_id))
    ).scalars().all()
    allocs = (
        await db.execute(select(DeliveryAllocation).where(DeliveryAllocation.scenario_id == scenario_id))
    ).scalars().all()
    plans = (
        await db.execute(select(LogisticsPlan).where(LogisticsPlan.scenario_id == scenario_id))
    ).scalars().all()
    locs = (
        await db.execute(select(EmergencyLocation).where(EmergencyLocation.scenario_id == scenario_id))
    ).scalars().all()
    vehicles = (await db.execute(select(Vehicle))).scalars().all()
    personnel = (await db.execute(select(Personnel))).scalars().all()
    items = (await db.execute(select(SupplyItem))).scalars().all()
    invs = (await db.execute(select(WarehouseInventory))).scalars().all()
    warehouses = (await db.execute(select(Warehouse))).scalars().all()

    item_map = {i.id: i for i in items}
    loc_map = {l.id: l for l in locs}
    wh_map = {w.id: w for w in warehouses}
    veh_map = {v.id: v for v in vehicles}

    total_req_units = sum(r.quantity_requested for r in reqs)
    total_deliv_units = sum(r.quantity_delivered for r in reqs)
    total_alloc_units = sum(r.quantity_allocated for r in reqs)
    unfulfilled_units = max(0, total_req_units - total_deliv_units)

    delivered_count = sum(1 for a in allocs if a.status == "delivered")
    delayed_count = sum(1 for a in allocs if a.status == "delayed")
    in_transit_count = sum(1 for a in allocs if a.status == "in_transit")

    deployed_personnel = sum(1 for p in personnel if p.availability in ("deployed", "en_route"))
    personnel_util_pct = round((deployed_personnel / max(1, len(personnel))) * 100.0, 1)

    active_vehicles = sum(1 for v in vehicles if v.status in ("in_transit", "assigned", "delayed"))
    vehicle_util_pct = round((active_vehicles / max(1, len(vehicles))) * 100.0, 1)

    # Category demand vs delivered breakdown
    cat_stats: dict[str, dict[str, int]] = {}
    for r in reqs:
        cat = item_map[r.item_id].category if r.item_id in item_map else "other"
        entry = cat_stats.setdefault(cat, {"requested": 0, "allocated": 0, "delivered": 0})
        entry["requested"] += r.quantity_requested
        entry["allocated"] += r.quantity_allocated
        entry["delivered"] += r.quantity_delivered

    category_breakdown = [
        {"category": k.title(), **v} for k, v in cat_stats.items()
    ]

    # Warehouse stock consumption
    wh_stock = []
    for w in warehouses:
        w_invs = [i for i in invs if i.warehouse_id == w.id]
        avail = sum(i.quantity_available for i in w_invs)
        reserved = sum(i.quantity_reserved for i in w_invs)
        wh_stock.append({"warehouse": w.name, "code": w.code, "available": avail, "reserved": reserved})

    # Detailed delivery rows
    delivery_rows = [
        {
            "id": a.id,
            "warehouse": wh_map[a.warehouse_id].name if a.warehouse_id in wh_map else f"WH-{a.warehouse_id}",
            "location": loc_map[a.location_id].name if a.location_id in loc_map else f"Loc-{a.location_id}",
            "item": item_map[a.item_id].name if a.item_id in item_map else f"Item-{a.item_id}",
            "vehicle": veh_map[a.vehicle_id].callsign if a.vehicle_id in veh_map else f"Veh-{a.vehicle_id}",
            "mode": a.route_mode,
            "quantity": a.quantity_allocated,
            "eta_min": a.estimated_time_min,
            "status": a.status,
            "progress_pct": a.progress_pct,
        }
        for a in allocs
    ]

    return {
        "scenario": {
            "id": scenario.id,
            "name": scenario.name,
            "disaster_type": scenario.disaster_type,
            "severity": scenario.severity,
            "region_name": scenario.region_name,
            "affected_population": scenario.affected_population,
        },
        "kpis": {
            "total_requested_units": total_req_units,
            "total_allocated_units": total_alloc_units,
            "total_delivered_units": total_deliv_units,
            "unfulfilled_units": unfulfilled_units,
            "fulfilment_rate_pct": round((total_deliv_units / max(1, total_req_units)) * 100.0, 1),
            "deliveries_total": len(allocs),
            "deliveries_completed": delivered_count,
            "deliveries_in_transit": in_transit_count,
            "deliveries_delayed": delayed_count,
            "vehicle_utilisation_pct": vehicle_util_pct,
            "personnel_utilisation_pct": personnel_util_pct,
        },
        "category_breakdown": category_breakdown,
        "warehouse_stock": wh_stock,
        "scenario_plans": [
            {
                "id": p.id,
                "name": p.name,
                "objective_mode": p.objective_mode,
                "status": p.status,
                "expected_fulfilment_rate": p.expected_fulfilment_rate,
                "avg_delivery_time_min": p.avg_delivery_time_min,
                "total_distance_km": p.total_distance_km,
                "vehicles_used": p.vehicles_used,
                "solve_time_ms": p.solve_time_ms,
            }
            for p in plans
        ],
        "deliveries": delivery_rows,
    }


def export_report_csv(report: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    sc = report["scenario"]
    kpis = report["kpis"]
    writer.writerow(["iHELP Operational Logistics Report", sc["name"], sc["disaster_type"], sc["region_name"]])
    writer.writerow([])
    writer.writerow(["KPI Metric", "Value"])
    for k, v in kpis.items():
        writer.writerow([k, v])
    writer.writerow([])
    writer.writerow(["Delivery ID", "Warehouse", "Destination", "Supply Item", "Vehicle", "Mode", "Quantity", "ETA (min)", "Status", "Progress %"])
    for d in report["deliveries"]:
        writer.writerow([
            d["id"], d["warehouse"], d["location"], d["item"], d["vehicle"],
            d["mode"], d["quantity"], d["eta_min"], d["status"], d["progress_pct"]
        ])
    return buf.getvalue()


def export_report_pdf(report: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title="iHELP Operational Report")
    styles = getSampleStyleSheet()
    elements = []

    sc = report["scenario"]
    kpis = report["kpis"]

    elements.append(Paragraph(f"iHELP Operational Logistics Report: {sc['name']}", styles["Title"]))
    elements.append(
        Paragraph(
            f"Disaster Type: {sc['disaster_type'].title()} | Severity: {sc['severity'].upper()} | "
            f"Region: {sc['region_name']} | Affected Population: {sc['affected_population']:,}",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 14))

    kpi_data = [
        ["Metric", "Value", "Metric", "Value"],
        ["Requested Units", f"{kpis['total_requested_units']:,}", "Delivered Units", f"{kpis['total_delivered_units']:,}"],
        ["Unfulfilled Units", f"{kpis['unfulfilled_units']:,}", "Fulfilment Rate", f"{kpis['fulfilment_rate_pct']}%"],
        ["Completed Deliveries", str(kpis["deliveries_completed"]), "Delayed Deliveries", str(kpis["deliveries_delayed"])],
        ["Vehicle Utilisation", f"{kpis['vehicle_utilisation_pct']}%", "Personnel Utilisation", f"{kpis['personnel_utilisation_pct']}%"],
    ]
    kpi_table = Table(kpi_data, colWidths=[130, 100, 130, 100])
    kpi_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("PADDING", (0, 0), (-1, -1), 6),
        ])
    )
    elements.append(kpi_table)
    elements.append(Spacer(1, 16))

    elements.append(Paragraph("Active & Scheduled Delivery Allocations", styles["Heading2"]))
    deliv_data = [["ID", "Origin", "Destination", "Item", "Vehicle", "Qty", "Status"]]
    for d in report["deliveries"][:25]:
        deliv_data.append([
            str(d["id"]),
            d["warehouse"][:22],
            d["location"][:22],
            d["item"][:20],
            d["vehicle"],
            str(d["quantity"]),
            d["status"].upper(),
        ])
    deliv_table = Table(deliv_data, colWidths=[28, 105, 105, 95, 65, 40, 62])
    deliv_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("PADDING", (0, 0), (-1, -1), 5),
        ])
    )
    elements.append(deliv_table)

    doc.build(elements)
    return buf.getvalue()
