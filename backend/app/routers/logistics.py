from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    AgentMissionRun,
    DeliveryAllocation,
    EmergencyLocation,
    EmergencyRequest,
    LogisticsPlan,
    RouteSegment,
    SupplyItem,
    Vehicle,
    Warehouse,
    WarehouseInventory,
)
from app.schemas import OptimizeRequest
from app.services.optimizer import apply_plan_dispatch, run_logistics_optimization

router = APIRouter(prefix="/api/logistics", tags=["logistics"])


@router.post("/optimize")
async def optimize_logistics(payload: OptimizeRequest, db: AsyncSession = Depends(get_db)):
    try:
        result = await run_logistics_optimization(
            db=db,
            scenario_id=payload.scenario_id,
            plan_name=payload.plan_name,
            objective_mode=payload.objective_mode,
            avoid_weather_risk=payload.avoid_weather_risk,
            respect_compatibility=payload.respect_compatibility,
            commit_and_dispatch=payload.commit_and_dispatch,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/plans")
async def list_plans(scenario_id: int | None = Query(default=None), db: AsyncSession = Depends(get_db)):
    stmt = select(LogisticsPlan).order_by(LogisticsPlan.id.desc())
    if scenario_id:
        stmt = stmt.where(LogisticsPlan.scenario_id == scenario_id)
    plans = (await db.execute(stmt)).scalars().all()
    allocs = (await db.execute(select(DeliveryAllocation))).scalars().all()
    whs = {w.id: w for w in (await db.execute(select(Warehouse))).scalars().all()}
    locs = {l.id: l for l in (await db.execute(select(EmergencyLocation))).scalars().all()}
    vehs = {v.id: v for v in (await db.execute(select(Vehicle))).scalars().all()}
    items = {i.id: i for i in (await db.execute(select(SupplyItem))).scalars().all()}

    res = []
    for p in plans:
        p_allocs = [a for a in allocs if a.plan_id == p.id]
        res.append(
            {
                "id": p.id,
                "scenario_id": p.scenario_id,
                "name": p.name,
                "objective_mode": p.objective_mode,
                "status": p.status,
                "total_demand_units": p.total_demand_units,
                "total_allocated_units": p.total_allocated_units,
                "unfulfilled_units": p.unfulfilled_units,
                "expected_fulfilment_rate": p.expected_fulfilment_rate,
                "avg_delivery_time_min": p.avg_delivery_time_min,
                "total_distance_km": p.total_distance_km,
                "vehicles_used": p.vehicles_used,
                "solver_engine": p.solver_engine,
                "solver_status": p.solver_status,
                "solve_time_ms": p.solve_time_ms,
                "summary_notes": p.summary_notes,
                "created_at": p.created_at.isoformat() if p.created_at else None,
                "allocations": [
                    {
                        "id": a.id,
                        "request_id": a.request_id,
                        "warehouse_id": a.warehouse_id,
                        "warehouse_name": whs[a.warehouse_id].name if a.warehouse_id in whs else f"WH-{a.warehouse_id}",
                        "location_id": a.location_id,
                        "location_name": locs[a.location_id].name if a.location_id in locs else f"Loc-{a.location_id}",
                        "vehicle_id": a.vehicle_id,
                        "vehicle_callsign": vehs[a.vehicle_id].callsign if a.vehicle_id in vehs else f"Veh-{a.vehicle_id}",
                        "vehicle_name": vehs[a.vehicle_id].name if a.vehicle_id in vehs else "",
                        "item_id": a.item_id,
                        "item_name": items[a.item_id].name if a.item_id in items else f"Item-{a.item_id}",
                        "unit": items[a.item_id].unit if a.item_id in items else "units",
                        "quantity_allocated": a.quantity_allocated,
                        "route_mode": a.route_mode,
                        "route_name": a.route_name,
                        "route_waypoints": a.route_waypoints,
                        "alternative_route_waypoints": a.alternative_route_waypoints,
                        "distance_km": a.distance_km,
                        "estimated_time_min": a.estimated_time_min,
                        "priority_score": a.priority_score,
                        "expected_fulfilment_pct": a.expected_fulfilment_pct,
                        "status": a.status,
                        "progress_pct": a.progress_pct,
                        "weather_risk_flag": a.weather_risk_flag,
                        "weather_advisory": a.weather_advisory,
                    }
                    for a in p_allocs
                ],
            }
        )
    return res


@router.post("/plans/{plan_id}/dispatch")
async def dispatch_plan(plan_id: int, db: AsyncSession = Depends(get_db)):
    plan = await db.get(LogisticsPlan, plan_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    # Enforce human approval if this plan was generated by the autonomous multi-agent coordinator
    linked_mission = (
        await db.execute(select(AgentMissionRun).where(AgentMissionRun.logistics_plan_id == plan_id))
    ).scalars().first()
    if linked_mission and linked_mission.human_decision != "approved":
        raise HTTPException(
            status_code=403,
            detail="Human approval required in Agent Command Center before dispatching an autonomous multi-agent relief plan.",
        )
    if plan.status != "draft":
        raise HTTPException(status_code=400, detail=f"Plan #{plan_id} cannot be dispatched (current status: {plan.status}).")
    allocs = (
        await db.execute(select(DeliveryAllocation).where(DeliveryAllocation.plan_id == plan_id))
    ).scalars().all()
    if not allocs:
        raise HTTPException(status_code=400, detail="Plan has no allocations")

    whs = {w.id: w for w in (await db.execute(select(Warehouse))).scalars().all()}
    locs = {l.id: l for l in (await db.execute(select(EmergencyLocation))).scalars().all()}
    vehs = {v.id: v for v in (await db.execute(select(Vehicle))).scalars().all()}
    items = {i.id: i for i in (await db.execute(select(SupplyItem))).scalars().all()}
    reqs = {r.id: r for r in (await db.execute(select(EmergencyRequest))).scalars().all()}

    await apply_plan_dispatch(db, plan, allocs, whs, locs, vehs, items, reqs)
    await db.commit()
    return {"status": "dispatched", "plan_id": plan.id, "allocations_dispatched": len(allocs)}


@router.get("/deliveries")
async def list_deliveries(scenario_id: int | None = Query(default=None), db: AsyncSession = Depends(get_db)):
    stmt = select(DeliveryAllocation).order_by(DeliveryAllocation.id.desc())
    if scenario_id:
        stmt = stmt.where(DeliveryAllocation.scenario_id == scenario_id)
    allocs = (await db.execute(stmt)).scalars().all()
    whs = {w.id: w for w in (await db.execute(select(Warehouse))).scalars().all()}
    locs = {l.id: l for l in (await db.execute(select(EmergencyLocation))).scalars().all()}
    vehs = {v.id: v for v in (await db.execute(select(Vehicle))).scalars().all()}
    items = {i.id: i for i in (await db.execute(select(SupplyItem))).scalars().all()}

    return [
        {
            "id": a.id,
            "plan_id": a.plan_id,
            "scenario_id": a.scenario_id,
            "warehouse_id": a.warehouse_id,
            "warehouse_name": whs[a.warehouse_id].name if a.warehouse_id in whs else "",
            "location_id": a.location_id,
            "location_name": locs[a.location_id].name if a.location_id in locs else "",
            "vehicle_id": a.vehicle_id,
            "vehicle_callsign": vehs[a.vehicle_id].callsign if a.vehicle_id in vehs else "",
            "item_id": a.item_id,
            "item_name": items[a.item_id].name if a.item_id in items else "",
            "quantity_allocated": a.quantity_allocated,
            "route_mode": a.route_mode,
            "route_name": a.route_name,
            "route_waypoints": a.route_waypoints,
            "alternative_route_waypoints": a.alternative_route_waypoints,
            "distance_km": a.distance_km,
            "estimated_time_min": a.estimated_time_min,
            "priority_score": a.priority_score,
            "status": a.status,
            "progress_pct": a.progress_pct,
            "weather_risk_flag": a.weather_risk_flag,
            "weather_advisory": a.weather_advisory,
        }
        for a in allocs
    ]


@router.post("/deliveries/{delivery_id}/complete")
async def complete_delivery_manually(delivery_id: int, db: AsyncSession = Depends(get_db)):
    alloc = await db.get(DeliveryAllocation, delivery_id)
    if not alloc:
        raise HTTPException(status_code=404, detail="Delivery allocation not found")
    if alloc.status == "delivered":
        return {"status": "already_delivered", "id": delivery_id}

    alloc.status = "delivered"
    alloc.progress_pct = 100.0
    alloc.completed_at = datetime.now(timezone.utc)

    inv = (
        await db.execute(
            select(WarehouseInventory).where(
                WarehouseInventory.warehouse_id == alloc.warehouse_id,
                WarehouseInventory.item_id == alloc.item_id,
            )
        )
    ).scalars().first()
    if inv:
        deduct = min(alloc.quantity_allocated, inv.quantity_available)
        inv.quantity_available = max(0, inv.quantity_available - deduct)
        inv.quantity_reserved = max(0, inv.quantity_reserved - deduct)
        inv.quantity_in_transit = max(0, inv.quantity_in_transit - deduct)

    req = await db.get(EmergencyRequest, alloc.request_id)
    if req:
        req.quantity_delivered = min(req.quantity_requested, req.quantity_delivered + alloc.quantity_allocated)
        req.status = "fulfilled" if req.quantity_delivered >= req.quantity_requested else "allocated"

    veh = await db.get(Vehicle, alloc.vehicle_id)
    if veh:
        other_active = (
            await db.execute(
                select(DeliveryAllocation).where(
                    DeliveryAllocation.vehicle_id == veh.id,
                    DeliveryAllocation.id != alloc.id,
                    DeliveryAllocation.status.in_(["in_transit", "delayed"]),
                )
            )
        ).scalars().first()
        if not other_active:
            veh.status = "available"
            veh.cargo_summary = []
            veh.destination_name = None
            veh.progress_pct = 0.0

    # Check if parent plan & linked mission are now fully delivered
    plan_allocs = (
        await db.execute(select(DeliveryAllocation).where(DeliveryAllocation.plan_id == alloc.plan_id))
    ).scalars().all()
    if plan_allocs and all(a.status == "delivered" for a in plan_allocs):
        plan = await db.get(LogisticsPlan, alloc.plan_id)
        if plan:
            plan.status = "completed"
        mission = (
            await db.execute(select(AgentMissionRun).where(AgentMissionRun.logistics_plan_id == alloc.plan_id))
        ).scalars().first()
        if mission and mission.status == "approved_dispatched":
            mission.status = "completed"

    await db.commit()
    return {"status": "delivered", "id": delivery_id}


@router.get("/routes")
async def list_routes(scenario_id: int | None = Query(default=None), db: AsyncSession = Depends(get_db)):
    stmt = select(RouteSegment)
    if scenario_id:
        stmt = stmt.where(RouteSegment.scenario_id == scenario_id)
    routes = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": r.id,
            "scenario_id": r.scenario_id,
            "name": r.name,
            "origin_warehouse_id": r.origin_warehouse_id,
            "dest_location_id": r.dest_location_id,
            "mode": r.mode,
            "distance_km": r.distance_km,
            "base_time_min": r.base_time_min,
            "current_time_min": r.current_time_min,
            "status": r.status,
            "risk_level": r.risk_level,
            "waypoints": r.waypoints,
            "bypass_waypoints": r.bypass_waypoints,
        }
        for r in routes
    ]


@router.patch("/routes/{route_id}/status")
async def toggle_route_status(route_id: int, status: str = Query(...), db: AsyncSession = Depends(get_db)):
    seg = await db.get(RouteSegment, route_id)
    if not seg:
        raise HTTPException(status_code=404, detail="Route segment not found")
    if status not in ("open", "flooded", "blocked", "congested"):
        raise HTTPException(status_code=400, detail="Invalid route status")
    seg.status = status
    seg.risk_level = "critical" if status == "blocked" else ("high" if status == "flooded" else "low")
    await db.commit()
    return {"id": seg.id, "status": seg.status, "risk_level": seg.risk_level}
