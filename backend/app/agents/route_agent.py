from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentMessage, AgentOutput, AgentSharedState
from app.models import RouteSegment
from app.services.weather_service import evaluate_weather_impact


async def execute_route_agent(db: AsyncSession, state: AgentSharedState) -> AgentOutput:
    """Route Agent: evaluates corridor safety against weather hazards, excludes blocked roads, recommends bypasses."""
    impact = await evaluate_weather_impact(db, state.scenario_id)
    routes = (
        await db.execute(select(RouteSegment).where(RouteSegment.scenario_id == state.scenario_id))
    ).scalars().all()

    blocked = []
    flooded = []
    safe_routes = []
    bypass_ready = []

    for seg in routes:
        entry = {
            "route_id": seg.id,
            "name": seg.name,
            "mode": seg.mode,
            "status": seg.status,
            "risk_level": seg.risk_level,
            "distance_km": seg.distance_km,
            "current_time_min": seg.current_time_min,
            "has_bypass": bool(seg.bypass_waypoints),
        }
        if seg.status == "blocked":
            blocked.append(entry)
        elif seg.status == "flooded":
            flooded.append(entry)
            if seg.bypass_waypoints:
                bypass_ready.append(entry)
        else:
            safe_routes.append(entry)

    findings = [
        f"Evaluated {len(routes)} multimodal transport corridor(s) in scenario #{state.scenario_id}.",
        f"Corridor health — Safe/Open: {len(safe_routes)}, Flooded/Risky: {len(flooded)}, Blocked/Washout: {len(blocked)}.",
        f"Identified {len(bypass_ready)} flooded road(s) with pre-computed elevated bypass corridors.",
    ]
    decisions = [
        f"Excluded {len(blocked)} blocked corridor(s) from optimizer feasibility graph."
        if blocked
        else "No fully blocked corridors detected.",
        f"Recommended elevated bypass or water/air modal shift for {len(flooded)} flooded road corridor(s)."
        if flooded
        else "Primary road, river, and air corridors cleared for dispatch.",
    ]
    warnings = [f"BLOCKED: {b['name']} ({b['mode'].upper()})" for b in blocked] + [
        f"FLOODED: {f['name']} — {'Bypass available' if f['has_bypass'] else 'Switch to boat/air'}"
        for f in flooded
    ]

    payload = {
        "total_routes": len(routes),
        "safe_routes": safe_routes,
        "flooded_routes": flooded,
        "blocked_routes": blocked,
        "bypass_ready_count": len(bypass_ready),
        "recommendations": impact["recommendations"],
    }

    msgs = [
        AgentMessage(
            sender="Route Agent",
            recipient="Coordinator Agent",
            message_type="constraint",
            summary=f"Routing constraints: {len(blocked)} blocked excluded, {len(flooded)} flooded flagged ({len(bypass_ready)} with bypass).",
            payload=payload,
        )
    ]

    return AgentOutput(
        agent_name="Route Agent",
        agent_role="Hazard-Aware Corridor & Bypass Planner",
        status="completed",
        findings=findings,
        decisions=decisions,
        warnings=warnings,
        data=payload,
        outgoing_messages=msgs,
    )
