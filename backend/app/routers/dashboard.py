from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    AlertLog,
    DeliveryAllocation,
    DisasterScenario,
    EmergencyLocation,
    EmergencyRequest,
    Personnel,
    SupplyItem,
    Vehicle,
    Warehouse,
    WarehouseInventory,
    WeatherObservation,
)

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard/overview")
async def get_dashboard_overview(
    scenario_id: int | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    scenarios = (await db.execute(select(DisasterScenario))).scalars().all()
    if not scenarios:
        return {"scenarios": [], "kpis": {}, "alerts": []}

    active_sc = None
    if scenario_id:
        active_sc = next((s for s in scenarios if s.id == scenario_id), None)
    if not active_sc:
        active_sc = next((s for s in scenarios if s.status == "active"), scenarios[0])

    sid = active_sc.id
    locs = (await db.execute(select(EmergencyLocation).where(EmergencyLocation.scenario_id == sid))).scalars().all()
    reqs = (await db.execute(select(EmergencyRequest).where(EmergencyRequest.scenario_id == sid))).scalars().all()
    allocs = (await db.execute(select(DeliveryAllocation).where(DeliveryAllocation.scenario_id == sid))).scalars().all()
    weather = (await db.execute(select(WeatherObservation).where(WeatherObservation.scenario_id == sid))).scalars().all()
    vehicles = (await db.execute(select(Vehicle))).scalars().all()
    personnel = (await db.execute(select(Personnel))).scalars().all()
    invs = (await db.execute(select(WarehouseInventory))).scalars().all()
    items = (await db.execute(select(SupplyItem))).scalars().all()
    warehouses = (await db.execute(select(Warehouse))).scalars().all()
    alerts = (
        await db.execute(select(AlertLog).order_by(AlertLog.created_at.desc()).limit(15))
    ).scalars().all()

    item_map = {i.id: i for i in items}
    active_scenarios_count = sum(1 for s in scenarios if s.status == "active")
    total_affected_pop = sum(s.affected_population for s in scenarios if s.status == "active") or active_sc.affected_population
    pending_requests = sum(1 for r in reqs if r.status in ("pending", "delayed", "allocated"))
    total_avail_supplies = sum(i.quantity_available for i in invs)
    active_vehicles = sum(1 for v in vehicles if v.status in ("in_transit", "assigned", "delayed"))
    avail_personnel = sum(1 for p in personnel if p.availability == "available")
    deliveries_completed = sum(1 for a in allocs if a.status == "delivered")
    deliveries_delayed = sum(1 for a in allocs if a.status == "delayed")
    deliveries_in_transit = sum(1 for a in allocs if a.status == "in_transit")
    critical_alerts_count = sum(1 for al in alerts if al.severity == "critical" and not al.acknowledged)
    weather_disruptions = sum(1 for w in weather if w.flood_risk in ("high", "extreme"))

    # Category chart data
    cat_agg: dict[str, dict[str, int]] = {}
    for r in reqs:
        cat = item_map[r.item_id].category if r.item_id in item_map else "other"
        entry = cat_agg.setdefault(cat, {"requested": 0, "allocated": 0, "delivered": 0})
        entry["requested"] += r.quantity_requested
        entry["allocated"] += r.quantity_allocated
        entry["delivered"] += r.quantity_delivered

    supply_vs_demand = [
        {"category": k.title(), **v} for k, v in cat_agg.items()
    ]

    # Vehicle mode distribution
    mode_counts: dict[str, dict[str, int]] = {}
    for v in vehicles:
        m = mode_counts.setdefault(v.transport_mode.title(), {"total": 0, "active": 0, "available": 0})
        m["total"] += 1
        if v.status == "available":
            m["available"] += 1
        else:
            m["active"] += 1

    return {
        "active_scenario": {
            "id": active_sc.id,
            "name": active_sc.name,
            "disaster_type": active_sc.disaster_type,
            "status": active_sc.status,
            "severity": active_sc.severity,
            "region_name": active_sc.region_name,
            "center_lat": active_sc.center_lat,
            "center_lng": active_sc.center_lng,
            "radius_km": active_sc.radius_km,
            "affected_population": active_sc.affected_population,
        },
        "kpis": {
            "active_scenarios": active_scenarios_count,
            "total_affected_population": total_affected_pop,
            "pending_emergency_requests": pending_requests,
            "available_supplies": total_avail_supplies,
            "active_transport_vehicles": active_vehicles,
            "total_vehicles": len(vehicles),
            "personnel_available": avail_personnel,
            "total_personnel": len(personnel),
            "deliveries_completed": deliveries_completed,
            "deliveries_in_transit": deliveries_in_transit,
            "delayed_deliveries": deliveries_delayed,
            "critical_alerts": critical_alerts_count,
            "weather_disruptions": weather_disruptions,
        },
        "charts": {
            "supply_vs_demand": supply_vs_demand,
            "fleet_by_mode": [{"mode": k, **v} for k, v in mode_counts.items()],
            "weather_severity": [
                {
                    "zone": w.zone_name.split()[0],
                    "rainfall": w.rainfall_mm_hr,
                    "wind": w.wind_speed_kmh,
                    "risk": w.flood_risk,
                }
                for w in weather
            ],
        },
        "map_summary": {
            "warehouses": [
                {"id": w.id, "name": w.name, "code": w.code, "lat": w.lat, "lng": w.lng, "status": w.status}
                for w in warehouses
            ],
            "locations": [
                {
                    "id": l.id,
                    "name": l.name,
                    "location_type": l.location_type,
                    "lat": l.lat,
                    "lng": l.lng,
                    "priority_level": l.priority_level,
                    "accessibility_status": l.accessibility_status,
                    "population_affected": l.population_affected,
                }
                for l in locs
            ],
            "vehicles": [
                {
                    "id": v.id,
                    "name": v.name,
                    "callsign": v.callsign,
                    "vehicle_type": v.vehicle_type,
                    "transport_mode": v.transport_mode,
                    "lat": v.current_lat,
                    "lng": v.current_lng,
                    "status": v.status,
                    "destination_name": v.destination_name,
                    "progress_pct": v.progress_pct,
                }
                for v in vehicles
            ],
        },
        "alerts": [
            {
                "id": al.id,
                "severity": al.severity,
                "category": al.category,
                "title": al.title,
                "message": al.message,
                "acknowledged": al.acknowledged,
                "created_at": al.created_at.isoformat(),
            }
            for al in alerts
        ],
    }


@router.get("/alerts")
async def list_alerts(db: AsyncSession = Depends(get_db)):
    alerts = (await db.execute(select(AlertLog).order_by(AlertLog.created_at.desc()).limit(30))).scalars().all()
    return [
        {
            "id": a.id,
            "scenario_id": a.scenario_id,
            "severity": a.severity,
            "category": a.category,
            "title": a.title,
            "message": a.message,
            "acknowledged": a.acknowledged,
            "created_at": a.created_at.isoformat(),
        }
        for a in alerts
    ]


@router.post("/alerts/{alert_id}/acknowledge")
async def acknowledge_alert(alert_id: int, db: AsyncSession = Depends(get_db)):
    alert = await db.get(AlertLog, alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.acknowledged = True
    await db.commit()
    return {"status": "acknowledged", "id": alert_id}
