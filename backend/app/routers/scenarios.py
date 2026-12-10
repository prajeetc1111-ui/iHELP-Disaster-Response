from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.coordinator_agent import run_autonomous_coordination
from app.database import get_db
from app.models import (
    AgentAuditLog,
    AgentExecutionStep,
    AgentMissionRun,
    AlertLog,
    DeliveryAllocation,
    DisasterScenario,
    EmergencyLocation,
    EmergencyRequest,
    LogisticsPlan,
    Personnel,
    RouteSegment,
    ServiceOperation,
    SocialMediaReport,
    SupplyItem,
    Vehicle,
    Warehouse,
    WarehouseInventory,
    WeatherObservation,
)
from app.schemas import ScenarioCreate, ScenarioUpdate
from app.services.optimizer import compute_priority_score, haversine_km

router = APIRouter(prefix="/api/scenarios", tags=["scenarios"])


@router.get("")
async def list_scenarios(db: AsyncSession = Depends(get_db)):
    scenarios = (await db.execute(select(DisasterScenario).order_by(DisasterScenario.id.asc()))).scalars().all()
    locs = (await db.execute(select(EmergencyLocation))).scalars().all()
    reqs = (await db.execute(select(EmergencyRequest))).scalars().all()
    warehouses = (await db.execute(select(Warehouse))).scalars().all()

    result = []
    for s in scenarios:
        s_locs = [l for l in locs if l.scenario_id == s.id]
        s_reqs = [r for r in reqs if r.scenario_id == s.id]
        s_whs = [w for w in warehouses if w.scenario_id == s.id]
        result.append(
            {
                "id": s.id,
                "name": s.name,
                "disaster_type": s.disaster_type,
                "status": s.status,
                "severity": s.severity,
                "region_name": s.region_name,
                "center_lat": s.center_lat,
                "center_lng": s.center_lng,
                "radius_km": s.radius_km,
                "affected_population": s.affected_population,
                "participating_org_ids": s.participating_org_ids or [],
                "description": s.description,
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "launched_at": s.launched_at.isoformat() if s.launched_at else None,
                "location_count": len(s_locs),
                "request_count": len(s_reqs),
                "warehouse_count": len(s_whs),
                "locations": [
                    {
                        "id": l.id,
                        "name": l.name,
                        "location_type": l.location_type,
                        "lat": l.lat,
                        "lng": l.lng,
                        "population_affected": l.population_affected,
                        "priority_level": l.priority_level,
                        "accessibility_status": l.accessibility_status,
                        "allowed_modes": l.allowed_modes,
                    }
                    for l in s_locs
                ],
            }
        )
    return result


@router.post("", status_code=201)
async def create_scenario(payload: ScenarioCreate, db: AsyncSession = Depends(get_db)):
    sc = DisasterScenario(
        name=payload.name,
        disaster_type=payload.disaster_type,
        status="active" if payload.launch_immediately else "draft",
        severity=payload.severity,
        region_name=payload.region_name,
        center_lat=payload.center_lat,
        center_lng=payload.center_lng,
        radius_km=payload.radius_km,
        affected_population=payload.affected_population,
        participating_org_ids=payload.participating_org_ids,
        description=payload.description,
        launched_at=datetime.now(timezone.utc) if payload.launch_immediately else None,
    )
    db.add(sc)
    await db.flush()

    created_locs: dict[str, EmergencyLocation] = {}
    for loc_in in payload.locations:
        loc = EmergencyLocation(
            scenario_id=sc.id,
            name=loc_in.name,
            location_type=loc_in.location_type,
            lat=loc_in.lat,
            lng=loc_in.lng,
            population_affected=loc_in.population_affected,
            priority_level=loc_in.priority_level,
            accessibility_status=loc_in.accessibility_status,
            allowed_modes=loc_in.allowed_modes,
            notes=loc_in.notes,
        )
        db.add(loc)
        await db.flush()
        created_locs[loc.name] = loc

    # Create scenario-specific warehouses if specified
    items = (await db.execute(select(SupplyItem))).scalars().all()
    for wh_in in payload.warehouses:
        wh = Warehouse(
            scenario_id=sc.id,
            organisation_id=wh_in.organisation_id,
            name=wh_in.name,
            code=wh_in.code,
            lat=wh_in.lat,
            lng=wh_in.lng,
            capacity_tons=wh_in.capacity_tons,
            status="operational",
            address=wh_in.address,
        )
        db.add(wh)
        await db.flush()
        for item in items[:5]:
            db.add(
                WarehouseInventory(
                    warehouse_id=wh.id,
                    item_id=item.id,
                    quantity_available=250,
                    reorder_threshold=40,
                )
            )

    # Create initial emergency requests
    for sup_in in payload.supplies_needed:
        loc = created_locs.get(sup_in.location_name)
        if not loc and created_locs:
            loc = next(iter(created_locs.values()))
        if loc:
            req = EmergencyRequest(
                scenario_id=sc.id,
                location_id=loc.id,
                item_id=sup_in.item_id,
                quantity_requested=sup_in.quantity_requested,
                urgency=sup_in.urgency,
                deadline_hours=sup_in.deadline_hours,
                source="manual",
            )
            req.priority_score = compute_priority_score(req, loc)
            db.add(req)

    # Seed baseline weather observation for the new scenario area
    rain_default = 48.0 if payload.disaster_type in ("flood", "cyclone") else 5.0
    wind_default = 68.0 if payload.disaster_type == "cyclone" else (42.0 if payload.disaster_type == "wildfire" else 28.0)
    risk_default = "high" if payload.severity in ("high", "critical") else "moderate"
    db.add(
        WeatherObservation(
            scenario_id=sc.id,
            zone_name=f"{payload.region_name} Core Zone",
            lat=payload.center_lat,
            lng=payload.center_lng,
            condition=f"{payload.disaster_type.title()} Active Weather System",
            temperature_c=27.0,
            rainfall_mm_hr=rain_default,
            wind_speed_kmh=wind_default,
            visibility_km=3.5,
            flood_risk=risk_default,
            disruption_alert=f"Monitoring {payload.disaster_type} weather impact across {payload.region_name}.",
            forecast_6h=[
                {"hour": f"+{h}h", "rainfall_mm_hr": max(2, round(rain_default * (1 - h * 0.07), 1)), "wind_kmh": wind_default, "risk": risk_default}
                for h in range(1, 7)
            ],
        )
    )

    mission_id = None
    if payload.launch_immediately:
        # Ensure route segments exist between nearest warehouse and created locations
        all_whs = (await db.execute(select(Warehouse).where(Warehouse.status != "offline"))).scalars().all()
        if created_locs and all_whs:
            for loc in created_locs.values():
                nearest_wh = min(all_whs, key=lambda w: haversine_km(w.lat, w.lng, loc.lat, loc.lng))
                dist = haversine_km(nearest_wh.lat, nearest_wh.lng, loc.lat, loc.lng)
                mode = "water" if loc.accessibility_status == "cut_off" else "road"
                db.add(
                    RouteSegment(
                        scenario_id=sc.id,
                        name=f"{nearest_wh.code} → {loc.name}",
                        origin_warehouse_id=nearest_wh.id,
                        dest_location_id=loc.id,
                        mode=mode,
                        distance_km=dist,
                        base_time_min=round((dist / 40.0) * 60, 1),
                        current_time_min=round((dist / 35.0) * 60, 1),
                        status="open",
                        risk_level="moderate",
                        waypoints=[[nearest_wh.lat, nearest_wh.lng], [loc.lat, loc.lng]],
                    )
                )
        db.add(
            AlertLog(
                scenario_id=sc.id,
                severity="critical",
                category="scenario",
                title=f"Scenario Launched: {sc.name}",
                message=f"{sc.disaster_type.title()} response activated in {sc.region_name} affecting {sc.affected_population:,} people.",
            )
        )

    await db.commit()
    await db.refresh(sc)

    if payload.launch_immediately and created_locs:
        try:
            mission = await run_autonomous_coordination(
                db=db,
                scenario_id=sc.id,
                trigger_type="scenario_launch",
                warning_message=f"Scenario '{sc.name}' launched ({sc.disaster_type.upper()} in {sc.region_name}).",
            )
            mission_id = mission["id"]
        except Exception:
            mission_id = None

    return {"id": sc.id, "name": sc.name, "status": sc.status, "mission_id": mission_id}


@router.patch("/{scenario_id}")
async def update_scenario(scenario_id: int, payload: ScenarioUpdate, db: AsyncSession = Depends(get_db)):
    sc = await db.get(DisasterScenario, scenario_id)
    if not sc:
        raise HTTPException(status_code=404, detail="Scenario not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(sc, field, value)
    await db.commit()
    await db.refresh(sc)
    return {"id": sc.id, "name": sc.name, "status": sc.status, "severity": sc.severity}


@router.post("/{scenario_id}/launch")
async def launch_scenario(
    scenario_id: int,
    auto_coordinate: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
):
    sc = await db.get(DisasterScenario, scenario_id)
    if not sc:
        raise HTTPException(status_code=404, detail="Scenario not found")
    sc.status = "active"
    sc.launched_at = datetime.now(timezone.utc)

    # Ensure route segments exist between operational warehouses and scenario locations
    locs = (await db.execute(select(EmergencyLocation).where(EmergencyLocation.scenario_id == sc.id))).scalars().all()
    whs = (await db.execute(select(Warehouse).where(Warehouse.status != "offline"))).scalars().all()
    existing_routes = (await db.execute(select(RouteSegment).where(RouteSegment.scenario_id == sc.id))).scalars().all()
    if not existing_routes and locs and whs:
        for loc in locs:
            nearest_wh = min(whs, key=lambda w: haversine_km(w.lat, w.lng, loc.lat, loc.lng))
            dist = haversine_km(nearest_wh.lat, nearest_wh.lng, loc.lat, loc.lng)
            mode = "water" if loc.accessibility_status == "cut_off" else "road"
            db.add(
                RouteSegment(
                    scenario_id=sc.id,
                    name=f"{nearest_wh.code} → {loc.name}",
                    origin_warehouse_id=nearest_wh.id,
                    dest_location_id=loc.id,
                    mode=mode,
                    distance_km=dist,
                    base_time_min=round((dist / 40.0) * 60, 1),
                    current_time_min=round((dist / 35.0) * 60, 1),
                    status="open",
                    risk_level="moderate",
                    waypoints=[[nearest_wh.lat, nearest_wh.lng], [loc.lat, loc.lng]],
                )
            )

    db.add(
        AlertLog(
            scenario_id=sc.id,
            severity="critical",
            category="scenario",
            title=f"Emergency Scenario Activated: {sc.name}",
            message=f"All logistics, weather, and personnel channels engaged for {sc.region_name}.",
        )
    )
    await db.commit()

    mission_id = None
    if auto_coordinate and locs:
        try:
            mission = await run_autonomous_coordination(
                db=db,
                scenario_id=sc.id,
                trigger_type="scenario_launch",
                warning_message=f"Scenario '{sc.name}' launched ({sc.disaster_type.upper()} in {sc.region_name}).",
            )
            mission_id = mission["id"]
        except Exception:
            mission_id = None

    return {
        "id": sc.id,
        "status": sc.status,
        "launched_at": sc.launched_at.isoformat(),
        "mission_id": mission_id,
    }


@router.delete("/{scenario_id}")
async def delete_scenario(scenario_id: int, db: AsyncSession = Depends(get_db)):
    sc = await db.get(DisasterScenario, scenario_id)
    if not sc:
        raise HTTPException(status_code=404, detail="Scenario not found")
    # Clean up scenario-scoped records safely for both PostgreSQL and SQLite
    mission_ids = (
        await db.execute(select(AgentMissionRun.id).where(AgentMissionRun.scenario_id == scenario_id))
    ).scalars().all()
    if mission_ids:
        await db.execute(delete(AgentAuditLog).where(AgentAuditLog.mission_id.in_(mission_ids)))
        await db.execute(delete(AgentExecutionStep).where(AgentExecutionStep.mission_id.in_(mission_ids)))
        await db.execute(delete(AgentMissionRun).where(AgentMissionRun.id.in_(mission_ids)))
    for model in [
        DeliveryAllocation,
        LogisticsPlan,
        RouteSegment,
        ServiceOperation,
        SocialMediaReport,
        WeatherObservation,
        AlertLog,
    ]:
        await db.execute(delete(model).where(model.scenario_id == scenario_id))
    await db.execute(update(Vehicle).where(Vehicle.scenario_id == scenario_id).values(scenario_id=None))
    await db.execute(update(Warehouse).where(Warehouse.scenario_id == scenario_id).values(scenario_id=None))
    await db.execute(update(Personnel).where(Personnel.scenario_id == scenario_id).values(scenario_id=None))
    await db.delete(sc)
    await db.commit()
    return {"deleted": scenario_id}
