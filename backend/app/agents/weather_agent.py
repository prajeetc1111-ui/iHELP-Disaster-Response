from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentMessage, AgentOutput, AgentSharedState
from app.models import AlertLog, DisasterScenario, WeatherObservation
from app.services.weather_service import classify_flood_risk, evaluate_weather_impact


async def execute_weather_agent(db: AsyncSession, state: AgentSharedState) -> AgentOutput:
    """Weather Agent: analyses weather telemetry & incoming flood alerts, identifies affected zones."""
    scenario = await db.get(DisasterScenario, state.scenario_id)
    if not scenario:
        raise ValueError(f"Scenario {state.scenario_id} not found")

    zones = (
        await db.execute(select(WeatherObservation).where(WeatherObservation.scenario_id == state.scenario_id))
    ).scalars().all()

    # If triggered with an incoming flood warning measurement, apply it to matching or highest-risk zone
    if state.trigger_type == "flood_warning" and (state.rainfall_mm_hr is not None or state.wind_speed_kmh is not None):
        target_zone = None
        if state.zone_name:
            target_zone = next((z for z in zones if state.zone_name.lower() in z.zone_name.lower()), None)
        if not target_zone and zones:
            target_zone = zones[0]
        if target_zone:
            if state.rainfall_mm_hr is not None:
                target_zone.rainfall_mm_hr = round(state.rainfall_mm_hr, 1)
            if state.wind_speed_kmh is not None:
                target_zone.wind_speed_kmh = round(state.wind_speed_kmh, 1)
            risk, cond, alert_txt = classify_flood_risk(target_zone.rainfall_mm_hr, target_zone.wind_speed_kmh)
            target_zone.flood_risk = risk
            target_zone.condition = cond
            target_zone.disruption_alert = state.warning_message or alert_txt
            db.add(
                AlertLog(
                    scenario_id=state.scenario_id,
                    severity="critical" if risk in ("high", "extreme") else "warning",
                    category="weather",
                    title=f"Flood Warning Triggered: {target_zone.zone_name}",
                    message=f"Incoming weather alert: {target_zone.rainfall_mm_hr} mm/hr rainfall, {target_zone.wind_speed_kmh} km/h wind ({risk.upper()} risk).",
                )
            )
            await db.commit()

    impact = await evaluate_weather_impact(db, state.scenario_id)
    zones = (
        await db.execute(select(WeatherObservation).where(WeatherObservation.scenario_id == state.scenario_id))
    ).scalars().all()

    extreme_zones = [z for z in zones if z.flood_risk == "extreme"]
    high_zones = [z for z in zones if z.flood_risk == "high"]
    affected_zones = [
        {
            "id": z.id,
            "zone_name": z.zone_name,
            "flood_risk": z.flood_risk,
            "rainfall_mm_hr": z.rainfall_mm_hr,
            "wind_speed_kmh": z.wind_speed_kmh,
            "visibility_km": z.visibility_km,
            "condition": z.condition,
            "disruption_alert": z.disruption_alert,
        }
        for z in zones
        if z.flood_risk in ("high", "extreme")
    ]

    max_rain = max((z.rainfall_mm_hr for z in zones), default=0.0)
    max_wind = max((z.wind_speed_kmh for z in zones), default=0.0)
    air_caution = max_wind >= 60.0

    findings = [
        f"Evaluated {len(zones)} weather observation sector(s) for {scenario.name}.",
        f"Identified {len(extreme_zones)} EXTREME and {len(high_zones)} HIGH flood-risk zone(s) (peak rainfall {max_rain:.1f} mm/hr, peak wind {max_wind:.1f} km/h).",
        f"Cross-referenced weather impact: {len(impact['disrupted_routes'])} road corridor(s) disrupted.",
    ]
    decisions = [
        "Flagged high/extreme flood zones for mandatory road avoidance or elevated highway bypass."
        if affected_zones
        else "Weather risk within normal operating envelope; standard corridors cleared.",
        "Issued high-wind airlift caution advisory for helicopter operations."
        if air_caution
        else "Air corridor wind speeds within safe rotary-wing limits.",
    ]
    warnings = [
        f"{z['zone_name']}: {z['rainfall_mm_hr']} mm/hr ({z['flood_risk'].upper()})"
        for z in affected_zones
    ]

    payload = {
        "total_zones": len(zones),
        "affected_zones": affected_zones,
        "extreme_count": len(extreme_zones),
        "high_count": len(high_zones),
        "max_rainfall_mm_hr": max_rain,
        "max_wind_kmh": max_wind,
        "air_caution": air_caution,
        "disrupted_route_ids": [r["route_id"] for r in impact["disrupted_routes"]],
    }

    msgs = [
        AgentMessage(
            sender="Weather Agent",
            recipient="Route Agent",
            message_type="alert",
            summary=f"{len(affected_zones)} severe flood/weather zone(s) require road hazard evaluation & bypass routing.",
            payload={"affected_zones": affected_zones, "air_caution": air_caution},
        ),
        AgentMessage(
            sender="Weather Agent",
            recipient="Coordinator Agent",
            message_type="analysis",
            summary=f"Weather assessment complete: peak {max_rain:.0f} mm/hr rain across {len(affected_zones)} critical zone(s).",
            payload=payload,
        ),
    ]

    return AgentOutput(
        agent_name="Weather Agent",
        agent_role="Meteorological & Flood-Risk Analyst",
        status="completed",
        findings=findings,
        decisions=decisions,
        warnings=warnings,
        data=payload,
        outgoing_messages=msgs,
    )
