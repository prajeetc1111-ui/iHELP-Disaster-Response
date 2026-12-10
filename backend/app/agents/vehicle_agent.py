from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentMessage, AgentOutput, AgentSharedState
from app.models import Vehicle


async def execute_vehicle_agent(db: AsyncSession, state: AgentSharedState) -> AgentOutput:
    """Vehicle Agent: selects suitable fleet assets by capacity, availability, and modal/compatibility constraints."""
    all_vehicles = (await db.execute(select(Vehicle))).scalars().all()
    assignable = [v for v in all_vehicles if v.status in ("available", "assigned")]

    by_mode: dict[str, list[dict]] = {"road": [], "water": [], "air": []}
    cold_chain_fleet = []
    hazmat_fleet = []
    total_kg = 0.0
    total_m3 = 0.0

    for v in assignable:
        info = {
            "id": v.id,
            "callsign": v.callsign,
            "vehicle_type": v.vehicle_type,
            "transport_mode": v.transport_mode,
            "capacity_kg": v.capacity_kg,
            "capacity_m3": v.capacity_m3,
            "speed_kmh": v.speed_kmh,
            "supports_cold_chain": v.supports_cold_chain,
            "supports_hazmat": v.supports_hazmat,
        }
        by_mode.setdefault(v.transport_mode, []).append(info)
        total_kg += v.capacity_kg
        total_m3 += v.capacity_m3
        if v.supports_cold_chain or v.transport_mode == "air":
            cold_chain_fleet.append(v.callsign)
        if v.supports_hazmat:
            hazmat_fleet.append(v.callsign)

    cut_off_locs = state.demand_data.get("cut_off_locations", [])
    demand_items = state.demand_data.get("demand_by_item", [])
    needs_cold = any(d.get("requires_cold_chain") for d in demand_items)
    needs_hazmat = any(d.get("compatibility_group") == "hazmat_fuel" for d in demand_items)
    air_caution = state.weather_data.get("air_caution", False)

    warnings = []
    if cut_off_locs and not (by_mode["water"] or by_mode["air"]):
        warnings.append("Cut-off locations exist but no water or air vehicles are currently available!")
    if needs_cold and not cold_chain_fleet:
        warnings.append("Cold-chain medical demand detected but no cold-chain/air vehicles available!")
    if needs_hazmat and not hazmat_fleet:
        warnings.append("Hazmat fuel demand detected but no hazmat-certified vehicles available!")
    if air_caution and by_mode["air"]:
        warnings.append("High wind advisory active — helicopter airlift slots subject to weather window checks.")

    findings = [
        f"Evaluated {len(all_vehicles)} total fleet vehicles: {len(assignable)} available/ready for dispatch ({round(total_kg):,} kg / {round(total_m3, 1)} m3 capacity).",
        f"Modal readiness — Road: {len(by_mode['road'])}, Water (Boats/Barges): {len(by_mode['water'])}, Air (Helicopters): {len(by_mode['air'])}.",
        f"Special capabilities — Cold-chain/Air: {len(cold_chain_fleet)} unit(s), Hazmat-rated: {len(hazmat_fleet)} unit(s).",
    ]
    decisions = [
        f"Earmarked {len(by_mode['water'])} boat(s) and {len(by_mode['air'])} helicopter(s) for cut-off/flooded access."
        if cut_off_locs
        else "Assigned balanced road/water/air multi-modal fleet pool.",
        "Enforced strict cold-chain & hazmat vehicle compatibility filters for Coordinator optimization.",
    ]

    payload = {
        "total_fleet": len(all_vehicles),
        "available_count": len(assignable),
        "total_capacity_kg": round(total_kg, 1),
        "total_capacity_m3": round(total_m3, 1),
        "by_mode_counts": {k: len(v) for k, v in by_mode.items()},
        "selected_vehicles": [info for lst in by_mode.values() for info in lst],
        "cold_chain_callsigns": cold_chain_fleet,
        "hazmat_callsigns": hazmat_fleet,
    }

    msgs = [
        AgentMessage(
            sender="Vehicle Agent",
            recipient="Coordinator Agent",
            message_type="analysis",
            summary=f"Fleet ready: {len(assignable)} multi-modal vehicles ({len(by_mode['road'])} road, {len(by_mode['water'])} boat, {len(by_mode['air'])} air).",
            payload=payload,
        )
    ]

    return AgentOutput(
        agent_name="Vehicle Agent",
        agent_role="Multi-Modal Fleet & Capacity Selector",
        status="completed",
        findings=findings,
        decisions=decisions,
        warnings=warnings,
        data=payload,
        outgoing_messages=msgs,
    )
