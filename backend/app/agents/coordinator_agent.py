import asyncio
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import (
    AgentMessage,
    AgentOutput,
    AgentSharedState,
    run_agent_with_resilience,
)
from app.agents.demand_agent import execute_demand_agent
from app.agents.route_agent import execute_route_agent
from app.agents.supply_agent import execute_supply_agent
from app.agents.vehicle_agent import execute_vehicle_agent
from app.agents.weather_agent import execute_weather_agent
from app.database import AsyncSessionLocal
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
    SupplyItem,
    Vehicle,
    Warehouse,
)
from app.services.optimizer import apply_plan_dispatch, run_logistics_optimization
from app.services.simulation import ws_manager


async def _run_in_isolated_session(fn, state: AgentSharedState) -> AgentOutput:
    async with AsyncSessionLocal() as session:
        return await fn(session, state)


async def run_autonomous_coordination(
    db: AsyncSession,
    scenario_id: int,
    trigger_type: str = "flood_warning",
    zone_name: str | None = None,
    rainfall_mm_hr: float | None = None,
    wind_speed_kmh: float | None = None,
    warning_message: str | None = None,
    timeout_seconds: float = 12.0,
) -> dict[str, Any]:
    """
    Coordinator Agent orchestrating all 6 autonomous agents asynchronously:
      Phase 1 (parallel): Weather Agent + Demand Agent
      Phase 2 (parallel): Supply Agent + Vehicle Agent + Route Agent
      Phase 3: Coordinator Agent conflict resolution + OR-Tools plan generation (awaiting human approval)
    """
    t_total = time.perf_counter()

    scenario = await db.get(DisasterScenario, scenario_id)
    if not scenario:
        raise ValueError(f"Scenario {scenario_id} not found")

    trigger_summary = warning_message or (
        f"{trigger_type.replace('_', ' ').title()} in {scenario.region_name} "
        f"(Severity: {scenario.severity.upper()}, Pop: {scenario.affected_population:,})"
    )

    state = AgentSharedState(
        scenario_id=scenario_id,
        trigger_type=trigger_type,
        trigger_summary=trigger_summary,
        zone_name=zone_name,
        rainfall_mm_hr=rainfall_mm_hr,
        wind_speed_kmh=wind_speed_kmh,
        warning_message=warning_message,
        timeout_seconds=timeout_seconds,
    )

    # Create mission run record immediately for auditability
    mission = AgentMissionRun(
        scenario_id=scenario_id,
        trigger_type=trigger_type,
        trigger_summary=trigger_summary,
        status="running",
        human_decision="pending",
        data_provenance="Simulated Operational Database (Internal OR-Tools + Local Weather/Demand Telemetry)",
    )
    db.add(mission)
    await db.commit()
    await db.refresh(mission)

    db.add(
        AgentAuditLog(
            mission_id=mission.id,
            scenario_id=scenario_id,
            actor="Coordinator Agent",
            action="MISSION_TRIGGERED",
            decision_detail=f"Triggered 6-agent coordination pipeline ({trigger_type}): {trigger_summary}",
            metadata_json={"trigger_type": trigger_type, "timeout_seconds": timeout_seconds},
        )
    )
    await db.commit()

    # Phase 1: Parallel Weather + Demand Analysis
    weather_out, demand_out = await asyncio.gather(
        run_agent_with_resilience(
            "Weather Agent",
            "Meteorological & Flood-Risk Analyst",
            lambda: _run_in_isolated_session(execute_weather_agent, state),
            timeout_seconds=timeout_seconds,
        ),
        run_agent_with_resilience(
            "Demand Agent",
            "Population Needs & Priority Modeler",
            lambda: _run_in_isolated_session(execute_demand_agent, state),
            timeout_seconds=timeout_seconds,
        ),
    )

    state.weather_data = weather_out.data
    state.demand_data = demand_out.data
    state.messages.extend(weather_out.outgoing_messages)
    state.messages.extend(demand_out.outgoing_messages)

    # Phase 2: Parallel Supply + Vehicle + Route Analysis (consuming Phase 1 findings)
    supply_out, vehicle_out, route_out = await asyncio.gather(
        run_agent_with_resilience(
            "Supply Agent",
            "Warehouse Stock & Allocation Auditor",
            lambda: _run_in_isolated_session(execute_supply_agent, state),
            timeout_seconds=timeout_seconds,
        ),
        run_agent_with_resilience(
            "Vehicle Agent",
            "Multi-Modal Fleet & Capacity Selector",
            lambda: _run_in_isolated_session(execute_vehicle_agent, state),
            timeout_seconds=timeout_seconds,
        ),
        run_agent_with_resilience(
            "Route Agent",
            "Hazard-Aware Corridor & Bypass Planner",
            lambda: _run_in_isolated_session(execute_route_agent, state),
            timeout_seconds=timeout_seconds,
        ),
    )

    state.supply_data = supply_out.data
    state.vehicle_data = vehicle_out.data
    state.route_data = route_out.data
    state.messages.extend(supply_out.outgoing_messages)
    state.messages.extend(vehicle_out.outgoing_messages)
    state.messages.extend(route_out.outgoing_messages)

    # Phase 3: Coordinator Agent Conflict Resolution + OR-Tools Draft Relief Plan
    coord_t0 = time.perf_counter()
    coord_started = datetime.now(timezone.utc)
    coord_findings: list[str] = []
    coord_decisions: list[str] = []
    coord_warnings: list[str] = []
    coord_status = "completed"
    coord_err: str | None = None
    opt_result: dict[str, Any] = {}
    proposed_snapshot: dict[str, Any] = {}

    try:
        # Conflict resolution logic across all 5 agent outputs
        has_weather_hazard = (weather_out.data.get("extreme_count", 0) + weather_out.data.get("high_count", 0)) > 0
        has_blocked_or_flooded = (
            len(route_out.data.get("blocked_routes", [])) + len(route_out.data.get("flooded_routes", []))
        ) > 0
        has_shortages = len(supply_out.data.get("shortages", [])) > 0
        has_cutoff = len(demand_out.data.get("cut_off_locations", [])) > 0
        avail_vehicles = vehicle_out.data.get("available_count", 0)
        mode_counts = vehicle_out.data.get("by_mode_counts", {})

        if avail_vehicles == 0:
            raise ValueError("Vehicle Agent reported 0 available vehicles for coordinated dispatch.")

        coord_findings.append(
            f"Vehicle Agent confirmed {avail_vehicles} assignable vehicles "
            f"(road={mode_counts.get('road', 0)}, water={mode_counts.get('water', 0)}, air={mode_counts.get('air', 0)})."
        )
        if has_cutoff and (mode_counts.get("water", 0) + mode_counts.get("air", 0)) > 0:
            coord_decisions.append(
                f"Matched {len(demand_out.data.get('cut_off_locations', []))} cut-off flood zone(s) to "
                f"{mode_counts.get('water', 0)} rescue boat(s) and {mode_counts.get('air', 0)} helicopter(s) from Vehicle Agent."
            )

        avoid_weather_risk = has_weather_hazard or has_blocked_or_flooded
        if has_shortages:
            objective_mode = "max_fulfilment"
            coord_decisions.append("Conflict resolved (Supply Deficit): Switched OR-Tools objective to 'max_fulfilment' to maximize critical priority coverage.")
        elif has_cutoff or weather_out.data.get("extreme_count", 0) > 0:
            objective_mode = "fastest"
            coord_decisions.append("Conflict resolved (Extreme Flood / Cut-off Zones): Selected 'fastest' objective prioritizing boats and airlift.")
        else:
            objective_mode = "balanced"
            coord_decisions.append("Selected 'balanced' multi-modal objective optimizing priority, ETA, and distance.")

        if avoid_weather_risk:
            coord_decisions.append("Enforced weather-safe bypass & blocked-road exclusion based on Weather + Route Agent constraints.")

        state.messages.append(
            AgentMessage(
                sender="Coordinator Agent",
                recipient="OR-Tools Solver",
                message_type="conflict_resolution",
                summary=f"Invoking OR-Tools CBC MILP (objective={objective_mode}, avoid_weather={avoid_weather_risk}, compatibility=True).",
                payload={"objective_mode": objective_mode, "avoid_weather_risk": avoid_weather_risk},
            )
        )

        # IMPORTANT: commit_and_dispatch=False so plan stays in 'draft' until explicit human approval!
        opt_result = await run_logistics_optimization(
            db=db,
            scenario_id=scenario_id,
            plan_name=f"Autonomous Coordinated Plan (Mission #{mission.id})",
            objective_mode=objective_mode,
            avoid_weather_risk=avoid_weather_risk,
            respect_compatibility=True,
            commit_and_dispatch=False,
        )

        plan_id = opt_result["plan_id"]
        mission.logistics_plan_id = plan_id

        # Build rich proposed plan snapshot for the UI & audit trail
        plan = await db.get(LogisticsPlan, plan_id)
        allocs = (
            await db.execute(select(DeliveryAllocation).where(DeliveryAllocation.plan_id == plan_id))
        ).scalars().all()
        whs = {w.id: w for w in (await db.execute(select(Warehouse))).scalars().all()}
        locs = {l.id: l for l in (await db.execute(select(EmergencyLocation))).scalars().all()}
        vehs = {v.id: v for v in (await db.execute(select(Vehicle))).scalars().all()}
        items = {i.id: i for i in (await db.execute(select(SupplyItem))).scalars().all()}

        unique_loc_ids = list(dict.fromkeys(a.location_id for a in allocs))
        unique_veh_ids = list(dict.fromkeys(a.vehicle_id for a in allocs))

        proposed_snapshot = {
            "plan_id": plan_id,
            "plan_name": plan.name if plan else "",
            "objective_mode": objective_mode,
            "solver_status": opt_result["solver_status"],
            "solve_time_ms": opt_result["solve_time_ms"],
            "expected_fulfilment_rate": opt_result["expected_fulfilment_rate"],
            "total_allocated_units": opt_result["total_allocated_units"],
            "total_demand_units": opt_result["total_demand_units"],
            "vehicles_used": opt_result["vehicles_used"],
            "affected_zones": weather_out.data.get("affected_zones", []),
            "affected_locations": [
                {
                    "id": lid,
                    "name": locs[lid].name,
                    "location_type": locs[lid].location_type,
                    "population_affected": locs[lid].population_affected,
                    "accessibility_status": locs[lid].accessibility_status,
                    "priority_level": locs[lid].priority_level,
                }
                for lid in unique_loc_ids
                if lid in locs
            ],
            "selected_vehicles": [
                {
                    "id": vid,
                    "callsign": vehs[vid].callsign,
                    "vehicle_type": vehs[vid].vehicle_type,
                    "transport_mode": vehs[vid].transport_mode,
                    "capacity_kg": vehs[vid].capacity_kg,
                }
                for vid in unique_veh_ids
                if vid in vehs
            ],
            "proposed_routes": [
                {
                    "route_name": a.route_name,
                    "mode": a.route_mode,
                    "distance_km": a.distance_km,
                    "eta_min": a.estimated_time_min,
                    "weather_risk": a.weather_risk_flag,
                }
                for a in allocs
            ],
            "allocations": [
                {
                    "allocation_id": a.id,
                    "warehouse": whs[a.warehouse_id].name if a.warehouse_id in whs else f"WH-{a.warehouse_id}",
                    "destination": locs[a.location_id].name if a.location_id in locs else f"Loc-{a.location_id}",
                    "item": items[a.item_id].name if a.item_id in items else f"Item-{a.item_id}",
                    "unit": items[a.item_id].unit if a.item_id in items else "units",
                    "quantity": a.quantity_allocated,
                    "vehicle": vehs[a.vehicle_id].callsign if a.vehicle_id in vehs else f"Veh-{a.vehicle_id}",
                    "mode": a.route_mode,
                    "route": a.route_name,
                    "eta_min": a.estimated_time_min,
                    "priority_score": a.priority_score,
                    "weather_risk": a.weather_risk_flag,
                }
                for a in allocs
            ],
        }

        coord_findings = coord_findings + [
            f"Synthesized structured inputs from 5 specialist agents across {len(state.messages)} inter-agent messages.",
            f"OR-Tools CBC solver returned {opt_result['solver_status']} in {opt_result['solve_time_ms']} ms.",
            f"Coordinated plan covers {opt_result['total_allocated_units']}/{opt_result['total_demand_units']} units ({opt_result['expected_fulfilment_rate']}%) using {opt_result['vehicles_used']} vehicles.",
        ]
        coord_decisions.append(
            f"Held Logistics Plan #{plan_id} in 'DRAFT / AWAITING APPROVAL' state — explicit human authorization required before fleet dispatch."
        )
        state.messages.append(
            AgentMessage(
                sender="Coordinator Agent",
                recipient="Human Commander",
                message_type="request",
                summary=f"Coordinated Relief Plan #{plan_id} ready for human review ({opt_result['expected_fulfilment_rate']}% fulfilment).",
                payload={"plan_id": plan_id, "fulfilment_rate": opt_result["expected_fulfilment_rate"]},
            )
        )
        mission.status = "awaiting_approval"
        mission.coordination_summary = (
            f"Coordinated 6-agent plan #{plan_id} ({objective_mode}): {opt_result['total_allocated_units']} units "
            f"allocated across {opt_result['vehicles_used']} vehicles ({opt_result['expected_fulfilment_rate']}% fulfilment). "
            f"Awaiting Human Commander approval."
        )
    except Exception as exc:
        coord_status = "failed"
        coord_err = f"{type(exc).__name__}: {exc}"
        coord_warnings.append(coord_err)
        mission.status = "failed"
        mission.coordination_summary = f"Coordination failed during optimization: {coord_err}"

    coord_out = AgentOutput(
        agent_name="Coordinator Agent",
        agent_role="Multi-Agent Conflict Resolver & Plan Synthesizer",
        status=coord_status,
        execution_time_ms=round((time.perf_counter() - coord_t0) * 1000.0, 2),
        retry_count=0,
        findings=coord_findings,
        decisions=coord_decisions,
        warnings=coord_warnings,
        data=opt_result,
        outgoing_messages=[],
        error_message=coord_err,
        started_at=coord_started,
        completed_at=datetime.now(timezone.utc),
    )

    all_outputs = [weather_out, demand_out, supply_out, vehicle_out, route_out, coord_out]
    for idx, out in enumerate(all_outputs, start=1):
        db.add(
            AgentExecutionStep(
                mission_id=mission.id,
                agent_name=out.agent_name,
                agent_role=out.agent_role,
                step_order=idx,
                status=out.status,
                execution_time_ms=out.execution_time_ms,
                retry_count=out.retry_count,
                findings=out.findings,
                decisions=out.decisions,
                warnings=out.warnings,
                output_payload=out.data,
                error_message=out.error_message,
                started_at=out.started_at,
                completed_at=out.completed_at,
            )
        )
        db.add(
            AgentAuditLog(
                mission_id=mission.id,
                scenario_id=scenario_id,
                actor=out.agent_name,
                action=f"STEP_{out.status.upper()}",
                decision_detail="; ".join(out.decisions) if out.decisions else (out.error_message or "Completed"),
                metadata_json={"execution_time_ms": out.execution_time_ms, "retry_count": out.retry_count},
            )
        )

    mission.total_execution_ms = round((time.perf_counter() - t_total) * 1000.0, 2)
    mission.proposed_plan_snapshot = proposed_snapshot
    mission.agent_messages = [m.to_dict() for m in state.messages]

    db.add(
        AlertLog(
            scenario_id=scenario_id,
            severity="warning" if mission.status == "awaiting_approval" else "critical",
            category="multi_agent",
            title=f"Multi-Agent Mission #{mission.id}: {mission.status.replace('_', ' ').title()}",
            message=mission.coordination_summary or "",
        )
    )

    await db.commit()
    await db.refresh(mission)

    await ws_manager.broadcast(
        {
            "event": "agent_mission_update",
            "mission_id": mission.id,
            "status": mission.status,
            "scenario_id": scenario_id,
        }
    )

    return await serialize_mission(db, mission)


async def approve_and_dispatch_mission(
    db: AsyncSession,
    mission_id: int,
    reviewed_by: str,
    review_notes: str | None = None,
    dispatch_immediately: bool = True,
) -> dict[str, Any]:
    mission = await db.get(AgentMissionRun, mission_id)
    if not mission:
        raise ValueError("Agent mission not found")
    if mission.human_decision == "rejected":
        raise PermissionError("Cannot approve a mission that has already been rejected.")
    if not mission.logistics_plan_id:
        raise ValueError("Mission does not have a valid generated logistics plan to dispatch.")

    mission.human_decision = "approved"
    mission.reviewed_by = reviewed_by
    mission.review_notes = review_notes or "Approved by Human Commander for immediate fleet dispatch."
    mission.reviewed_at = datetime.now(timezone.utc)

    db.add(
        AgentAuditLog(
            mission_id=mission.id,
            scenario_id=mission.scenario_id,
            actor=f"Human Commander ({reviewed_by})",
            action="HUMAN_APPROVED",
            decision_detail=mission.review_notes,
            metadata_json={"dispatch_immediately": dispatch_immediately},
        )
    )

    if dispatch_immediately:
        plan = await db.get(LogisticsPlan, mission.logistics_plan_id)
        if not plan:
            raise ValueError("Linked logistics plan not found")
        if plan.status == "draft":
            allocs = (
                await db.execute(select(DeliveryAllocation).where(DeliveryAllocation.plan_id == plan.id))
            ).scalars().all()
            whs = {w.id: w for w in (await db.execute(select(Warehouse))).scalars().all()}
            locs = {l.id: l for l in (await db.execute(select(EmergencyLocation))).scalars().all()}
            vehs = {v.id: v for v in (await db.execute(select(Vehicle))).scalars().all()}
            items = {i.id: i for i in (await db.execute(select(SupplyItem))).scalars().all()}
            reqs = {r.id: r for r in (await db.execute(select(EmergencyRequest))).scalars().all()}
            await apply_plan_dispatch(db, plan, allocs, whs, locs, vehs, items, reqs)

        mission.status = "approved_dispatched"
        db.add(
            AgentAuditLog(
                mission_id=mission.id,
                scenario_id=mission.scenario_id,
                actor="Coordinator Agent",
                action="DISPATCH_EXECUTED",
                decision_detail=f"Dispatched Logistics Plan #{mission.logistics_plan_id} after explicit human authorization.",
                metadata_json={"plan_id": mission.logistics_plan_id},
            )
        )

    await db.commit()
    await ws_manager.broadcast(
        {"event": "agent_mission_update", "mission_id": mission.id, "status": mission.status}
    )
    return await serialize_mission(db, mission)


async def reject_mission(
    db: AsyncSession,
    mission_id: int,
    reviewed_by: str,
    review_notes: str,
) -> dict[str, Any]:
    mission = await db.get(AgentMissionRun, mission_id)
    if not mission:
        raise ValueError("Agent mission not found")
    if mission.status in ("approved_dispatched", "completed"):
        raise PermissionError("Cannot reject a mission that has already been dispatched.")

    mission.human_decision = "rejected"
    mission.status = "rejected"
    mission.reviewed_by = reviewed_by
    mission.review_notes = review_notes
    mission.reviewed_at = datetime.now(timezone.utc)

    if mission.logistics_plan_id:
        plan = await db.get(LogisticsPlan, mission.logistics_plan_id)
        if plan and plan.status == "draft":
            plan.status = "archived"

    db.add(
        AgentAuditLog(
            mission_id=mission.id,
            scenario_id=mission.scenario_id,
            actor=f"Human Commander ({reviewed_by})",
            action="HUMAN_REJECTED",
            decision_detail=f"Plan rejected without dispatch: {review_notes}",
            metadata_json={"plan_id": mission.logistics_plan_id},
        )
    )
    await db.commit()
    await ws_manager.broadcast(
        {"event": "agent_mission_update", "mission_id": mission.id, "status": mission.status}
    )
    return await serialize_mission(db, mission)


async def serialize_mission(db: AsyncSession, mission: AgentMissionRun) -> dict[str, Any]:
    steps = (
        await db.execute(
            select(AgentExecutionStep)
            .where(AgentExecutionStep.mission_id == mission.id)
            .order_by(AgentExecutionStep.step_order.asc())
        )
    ).scalars().all()
    audits = (
        await db.execute(
            select(AgentAuditLog)
            .where(AgentAuditLog.mission_id == mission.id)
            .order_by(AgentAuditLog.id.asc())
        )
    ).scalars().all()

    live_deliveries = []
    if mission.logistics_plan_id:
        allocs = (
            await db.execute(
                select(DeliveryAllocation).where(DeliveryAllocation.plan_id == mission.logistics_plan_id)
            )
        ).scalars().all()
        locs = {l.id: l for l in (await db.execute(select(EmergencyLocation))).scalars().all()}
        vehs = {v.id: v for v in (await db.execute(select(Vehicle))).scalars().all()}
        items = {i.id: i for i in (await db.execute(select(SupplyItem))).scalars().all()}
        whs = {w.id: w for w in (await db.execute(select(Warehouse))).scalars().all()}
        for a in allocs:
            live_deliveries.append(
                {
                    "id": a.id,
                    "warehouse": whs[a.warehouse_id].name if a.warehouse_id in whs else "",
                    "destination": locs[a.location_id].name if a.location_id in locs else "",
                    "item": items[a.item_id].name if a.item_id in items else "",
                    "vehicle": vehs[a.vehicle_id].callsign if a.vehicle_id in vehs else "",
                    "mode": a.route_mode,
                    "quantity": a.quantity_allocated,
                    "status": a.status,
                    "progress_pct": a.progress_pct,
                    "eta_min": a.estimated_time_min,
                }
            )
        if (
            mission.status == "approved_dispatched"
            and live_deliveries
            and all(d["status"] == "delivered" for d in live_deliveries)
        ):
            mission.status = "completed"
            await db.commit()

    return {
        "id": mission.id,
        "scenario_id": mission.scenario_id,
        "trigger_type": mission.trigger_type,
        "trigger_summary": mission.trigger_summary,
        "status": mission.status,
        "logistics_plan_id": mission.logistics_plan_id,
        "human_decision": mission.human_decision,
        "reviewed_by": mission.reviewed_by,
        "review_notes": mission.review_notes,
        "reviewed_at": mission.reviewed_at.isoformat() if mission.reviewed_at else None,
        "total_execution_ms": mission.total_execution_ms,
        "coordination_summary": mission.coordination_summary,
        "proposed_plan": mission.proposed_plan_snapshot or {},
        "agent_messages": mission.agent_messages or [],
        "data_provenance": mission.data_provenance,
        "created_at": mission.created_at.isoformat() if mission.created_at else None,
        "steps": [
            {
                "id": s.id,
                "agent_name": s.agent_name,
                "agent_role": s.agent_role,
                "step_order": s.step_order,
                "status": s.status,
                "execution_time_ms": s.execution_time_ms,
                "retry_count": s.retry_count,
                "findings": s.findings or [],
                "decisions": s.decisions or [],
                "warnings": s.warnings or [],
                "output_payload": s.output_payload or {},
                "error_message": s.error_message,
                "started_at": s.started_at.isoformat() if s.started_at else None,
                "completed_at": s.completed_at.isoformat() if s.completed_at else None,
            }
            for s in steps
        ],
        "live_deliveries": live_deliveries,
        "audit_logs": [
            {
                "id": a.id,
                "actor": a.actor,
                "action": a.action,
                "decision_detail": a.decision_detail,
                "metadata": a.metadata_json or {},
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in audits
        ],
    }
