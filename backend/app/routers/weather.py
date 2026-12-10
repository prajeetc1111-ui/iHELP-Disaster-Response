from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import DeliveryAllocation, RouteSegment, WeatherObservation
from app.schemas import WeatherSimulateShift
from app.services.weather_service import evaluate_weather_impact, simulate_weather_shift

router = APIRouter(prefix="/api/weather", tags=["weather"])


@router.get("")
async def get_weather_dashboard(scenario_id: int | None = Query(default=None), db: AsyncSession = Depends(get_db)):
    stmt = select(WeatherObservation)
    if scenario_id:
        stmt = stmt.where(WeatherObservation.scenario_id == scenario_id)
    zones = (await db.execute(stmt)).scalars().all()
    sid = scenario_id or (zones[0].scenario_id if zones else 1)

    impact = await evaluate_weather_impact(db, sid)
    return {
        "zones": [
            {
                "id": z.id,
                "scenario_id": z.scenario_id,
                "zone_name": z.zone_name,
                "lat": z.lat,
                "lng": z.lng,
                "condition": z.condition,
                "temperature_c": z.temperature_c,
                "rainfall_mm_hr": z.rainfall_mm_hr,
                "wind_speed_kmh": z.wind_speed_kmh,
                "visibility_km": z.visibility_km,
                "flood_risk": z.flood_risk,
                "disruption_alert": z.disruption_alert,
                "forecast_6h": z.forecast_6h or [],
            }
            for z in zones
        ],
        "disrupted_routes": impact["disrupted_routes"],
        "recommendations": impact["recommendations"],
    }


@router.post("/simulate-shift")
async def trigger_weather_shift(payload: WeatherSimulateShift, db: AsyncSession = Depends(get_db)):
    result = await simulate_weather_shift(
        db=db,
        scenario_id=payload.scenario_id,
        zone_id=payload.zone_id,
        intensity_delta_mm=payload.intensity_delta_mm,
        wind_delta_kmh=payload.wind_delta_kmh,
    )
    return result


@router.post("/routes/{route_id}/apply-bypass")
async def apply_weather_bypass(route_id: int, db: AsyncSession = Depends(get_db)):
    seg = await db.get(RouteSegment, route_id)
    if not seg:
        raise HTTPException(status_code=404, detail="Route not found")
    if not seg.bypass_waypoints:
        raise HTTPException(status_code=400, detail="No elevated bypass route available for this corridor")

    # Apply bypass to matching active allocations
    allocs = (
        await db.execute(
            select(DeliveryAllocation).where(
                DeliveryAllocation.scenario_id == seg.scenario_id,
                DeliveryAllocation.route_name == seg.name,
                DeliveryAllocation.status.in_(["scheduled", "in_transit", "delayed"]),
            )
        )
    ).scalars().all()
    for a in allocs:
        a.route_waypoints = seg.bypass_waypoints
        a.weather_risk_flag = False
        a.status = "in_transit"
        a.weather_advisory = "Rerouted via elevated weather-safe bypass corridor."
    await db.commit()
    return {"route_id": route_id, "rerouted_allocations": len(allocs)}
