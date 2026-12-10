from typing import Any
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AlertLog, DeliveryAllocation, RouteSegment, WeatherObservation


def classify_flood_risk(rainfall_mm_hr: float, wind_speed_kmh: float) -> tuple[str, str, str | None]:
    if rainfall_mm_hr >= 55 or wind_speed_kmh >= 75:
        return (
            "extreme",
            "Severe Monsoon Cloudburst",
            "Flash flood & bridge inundation risk — suspend heavy road trucks, switch to rescue boats or air drops.",
        )
    if rainfall_mm_hr >= 32 or wind_speed_kmh >= 50:
        return (
            "high",
            "Heavy Rain & Gusts",
            "Low-lying feeder roads waterlogged — elevated highway bypass recommended.",
        )
    if rainfall_mm_hr >= 15 or wind_speed_kmh >= 30:
        return (
            "moderate",
            "Moderate Rain Showers",
            "Slippery road corridors; monitor river gauge levels.",
        )
    return ("low", "Overcast / Light Drizzle", None)


async def evaluate_weather_impact(db: AsyncSession, scenario_id: int) -> dict[str, Any]:
    """Cross-reference weather zones with route segments & active allocations, generating alternative routes."""
    zones = (
        await db.execute(select(WeatherObservation).where(WeatherObservation.scenario_id == scenario_id))
    ).scalars().all()
    routes = (
        await db.execute(select(RouteSegment).where(RouteSegment.scenario_id == scenario_id))
    ).scalars().all()
    allocs = (
        await db.execute(
            select(DeliveryAllocation).where(
                DeliveryAllocation.scenario_id == scenario_id,
                DeliveryAllocation.status.in_(["scheduled", "in_transit"]),
            )
        )
    ).scalars().all()

    disrupted_routes: list[dict[str, Any]] = []
    recommendations: list[dict[str, Any]] = []

    extreme_zones = [z for z in zones if z.flood_risk in ("high", "extreme")]

    for seg in routes:
        # Check if midpoint or endpoint is near an extreme/high zone
        seg_lat = seg.waypoints[len(seg.waypoints) // 2][0] if seg.waypoints else 26.15
        seg_lng = seg.waypoints[len(seg.waypoints) // 2][1] if seg.waypoints else 91.75

        matched_zone = None
        for wz in extreme_zones:
            if abs(seg_lat - wz.lat) < 0.28 and abs(seg_lng - wz.lng) < 0.32:
                matched_zone = wz
                break

        if matched_zone and seg.mode == "road":
            if seg.status == "blocked":
                seg.risk_level = "critical"
            elif matched_zone.flood_risk == "extreme":
                seg.status = "flooded"
                seg.risk_level = "critical"
                seg.current_time_min = round(seg.base_time_min * 1.75, 1)
            else:
                if seg.status == "open":
                    seg.status = "congested"
                seg.risk_level = "high"
                seg.current_time_min = round(seg.base_time_min * 1.35, 1)

            if not seg.bypass_waypoints and len(seg.waypoints) >= 2:
                p0 = seg.waypoints[0]
                p1 = seg.waypoints[-1]
                mid_lat = (p0[0] + p1[0]) / 2 + 0.045
                mid_lng = (p0[1] + p1[1]) / 2 - 0.035
                seg.bypass_waypoints = [p0, [round(mid_lat, 5), round(mid_lng, 5)], p1]

            disrupted_routes.append(
                {
                    "route_id": seg.id,
                    "route_name": seg.name,
                    "mode": seg.mode,
                    "status": seg.status,
                    "risk_level": seg.risk_level,
                    "zone_name": matched_zone.zone_name,
                    "rainfall_mm_hr": matched_zone.rainfall_mm_hr,
                    "has_bypass": bool(seg.bypass_waypoints),
                }
            )
            recommendations.append(
                {
                    "route_id": seg.id,
                    "route_name": seg.name,
                    "issue": f"{matched_zone.zone_name} experiencing {matched_zone.rainfall_mm_hr:.0f} mm/hr rainfall ({matched_zone.flood_risk} flood risk).",
                    "recommended_action": (
                        "Reroute via elevated NH-27/bypass corridor (+15% ETA)"
                        if seg.bypass_waypoints
                        else "Switch cargo from road truck to river rescue boat or airlift"
                    ),
                    "bypass_waypoints": seg.bypass_waypoints,
                }
            )
        elif not matched_zone and seg.status in ("congested", "flooded") and seg.mode == "road":
            # Keep manually blocked roads blocked, otherwise calm weather restores open status
            pass

    # Flag active allocations exposed to weather risk
    for alloc in allocs:
        if alloc.route_mode == "road" and any(r["route_name"] == alloc.route_name for r in disrupted_routes):
            alloc.weather_risk_flag = True
            alloc.weather_advisory = "Weather disruption on primary road corridor — alternative bypass route available."

    await db.commit()
    return {
        "scenario_id": scenario_id,
        "extreme_or_high_zones": len(extreme_zones),
        "disrupted_routes": disrupted_routes,
        "recommendations": recommendations,
    }


async def simulate_weather_shift(
    db: AsyncSession,
    scenario_id: int,
    zone_id: int | None,
    intensity_delta_mm: float,
    wind_delta_kmh: float,
) -> dict[str, Any]:
    stmt = select(WeatherObservation).where(WeatherObservation.scenario_id == scenario_id)
    if zone_id:
        stmt = stmt.where(WeatherObservation.id == zone_id)
    zones = (await db.execute(stmt)).scalars().all()
    for z in zones:
        z.rainfall_mm_hr = round(max(0.0, min(140.0, z.rainfall_mm_hr + intensity_delta_mm)), 1)
        z.wind_speed_kmh = round(max(5.0, min(160.0, z.wind_speed_kmh + wind_delta_kmh)), 1)
        z.visibility_km = round(max(0.5, 10.0 - (z.rainfall_mm_hr / 12.0)), 1)
        risk, cond, alert_txt = classify_flood_risk(z.rainfall_mm_hr, z.wind_speed_kmh)
        z.flood_risk = risk
        z.condition = cond
        z.disruption_alert = alert_txt
        z.forecast_6h = [
            {
                "hour": f"+{h}h",
                "rainfall_mm_hr": round(max(2.0, z.rainfall_mm_hr * (1.0 - h * 0.06)), 1),
                "wind_kmh": round(max(8.0, z.wind_speed_kmh * (1.0 - h * 0.04)), 1),
                "risk": risk if h <= 3 else ("moderate" if risk in ("high", "extreme") else risk),
            }
            for h in range(1, 7)
        ]

    if intensity_delta_mm > 15:
        db.add(
            AlertLog(
                scenario_id=scenario_id,
                severity="critical" if intensity_delta_mm >= 25 else "warning",
                category="weather",
                title="Storm Intensity Surge Detected",
                message=f"Rainfall surged by +{intensity_delta_mm:.0f} mm/hr across {len(zones)} sector(s). Route hazard reassessment triggered.",
            )
        )

    await db.commit()
    return await evaluate_weather_impact(db, scenario_id)
