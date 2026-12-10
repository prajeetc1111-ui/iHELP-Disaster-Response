import math
import time
from typing import Any
from ortools.linear_solver import pywraplp
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    AlertLog,
    DeliveryAllocation,
    DisasterScenario,
    EmergencyLocation,
    EmergencyRequest,
    LogisticsPlan,
    RouteSegment,
    SupplyItem,
    Vehicle,
    Warehouse,
    WarehouseInventory,
    WeatherObservation,
)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def compute_priority_score(req: EmergencyRequest, loc: EmergencyLocation) -> float:
    urgency_map = {"critical": 100.0, "high": 75.0, "medium": 50.0, "low": 25.0}
    base = urgency_map.get(req.urgency, 50.0)
    loc_bonus = loc.priority_level * 8.0
    deadline_bonus = max(0.0, 24.0 - req.deadline_hours) * 1.2
    return round(base + loc_bonus + deadline_bonus, 2)


def build_route_waypoints(
    wh: Warehouse,
    loc: EmergencyLocation,
    mode: str,
    avoid_weather: bool,
    weather_zones: list[WeatherObservation],
) -> tuple[list[list[float]], list[list[float]] | None, bool, str | None, float]:
    """Build primary waypoints, optional safe bypass waypoints, weather risk flag, advisory, and distance multiplier."""
    mid_lat = (wh.lat + loc.lat) / 2.0
    mid_lng = (wh.lng + loc.lng) / 2.0
    dlat = loc.lat - wh.lat
    dlng = loc.lng - wh.lng

    # Check proximity to severe weather zones
    weather_risk = False
    advisory = None
    penalty_mult = 1.0
    for wz in weather_zones:
        dist_mid = haversine_km(mid_lat, mid_lng, wz.lat, wz.lng)
        if dist_mid < 22.0 and wz.flood_risk in ("high", "extreme"):
            weather_risk = True
            advisory = (
                f"Weather hazard near {wz.zone_name}: {wz.condition} "
                f"({wz.rainfall_mm_hr:.0f} mm/hr, wind {wz.wind_speed_kmh:.0f} km/h)"
            )
            if mode == "road" and wz.flood_risk == "extreme":
                penalty_mult = 1.65
            elif mode == "air" and wz.wind_speed_kmh > 55:
                penalty_mult = 1.4
            else:
                penalty_mult = 1.25
            break

    if mode == "air":
        primary = [[wh.lat, wh.lng], [loc.lat, loc.lng]]
        bypass = None
    elif mode == "water":
        # River corridor slight curve
        primary = [
            [wh.lat, wh.lng],
            [round(mid_lat + 0.025, 5), round(mid_lng - 0.02, 5)],
            [loc.lat, loc.lng],
        ]
        bypass = None
    else:
        # Road corridor with intermediate waypoint
        primary = [
            [wh.lat, wh.lng],
            [round(mid_lat - dlng * 0.08, 5), round(mid_lng + dlat * 0.08, 5)],
            [loc.lat, loc.lng],
        ]
        bypass = None
        if weather_risk:
            # Generate elevated highway bypass on opposite side
            bypass = [
                [wh.lat, wh.lng],
                [round(mid_lat + dlng * 0.22 + 0.04, 5), round(mid_lng - dlat * 0.22 - 0.04, 5)],
                [round(loc.lat + 0.02, 5), round(loc.lng - 0.02, 5)],
                [loc.lat, loc.lng],
            ]
            if avoid_weather:
                primary, bypass = bypass, primary
                penalty_mult = 1.15

    return primary, bypass, weather_risk, advisory, penalty_mult


async def run_logistics_optimization(
    db: AsyncSession,
    scenario_id: int,
    plan_name: str = "OR-Tools Optimal Logistics Plan",
    objective_mode: str = "balanced",
    avoid_weather_risk: bool = True,
    respect_compatibility: bool = True,
    commit_and_dispatch: bool = False,
) -> dict[str, Any]:
    """
    Core Google OR-Tools MILP solver for multi-commodity, multi-modal disaster logistics.
    """
    t0 = time.perf_counter()

    scenario = await db.get(DisasterScenario, scenario_id)
    if not scenario:
        raise ValueError(f"Scenario {scenario_id} not found")

    locations = (
        await db.execute(select(EmergencyLocation).where(EmergencyLocation.scenario_id == scenario_id))
    ).scalars().all()
    loc_map = {l.id: l for l in locations}

    requests = (
        await db.execute(
            select(EmergencyRequest).where(
                EmergencyRequest.scenario_id == scenario_id,
                EmergencyRequest.status.in_(["pending", "allocated", "delayed"]),
            )
        )
    ).scalars().all()

    warehouses = (
        await db.execute(
            select(Warehouse).where(Warehouse.status != "offline")
        )
    ).scalars().all()
    # Prioritize scenario-assigned warehouses plus global hubs
    wh_map = {w.id: w for w in warehouses}

    inventories = (await db.execute(select(WarehouseInventory))).scalars().all()
    inv_map: dict[tuple[int, int], int] = {
        (inv.warehouse_id, inv.item_id): max(0, inv.quantity_available - inv.quantity_reserved)
        for inv in inventories
    }

    items = (await db.execute(select(SupplyItem))).scalars().all()
    item_map = {i.id: i for i in items}

    vehicles = (
        await db.execute(
            select(Vehicle).where(
                Vehicle.status.in_(["available", "assigned"])
            )
        )
    ).scalars().all()
    veh_map = {v.id: v for v in vehicles}

    routes = (
        await db.execute(select(RouteSegment).where(RouteSegment.scenario_id == scenario_id))
    ).scalars().all()
    route_lookup: dict[tuple[int, int, str], RouteSegment] = {
        (r.origin_warehouse_id, r.dest_location_id, r.mode): r for r in routes
    }

    weather_zones = (
        await db.execute(select(WeatherObservation).where(WeatherObservation.scenario_id == scenario_id))
    ).scalars().all()

    # Filter active demands with remaining quantity
    active_requests = [
        r for r in requests if (r.quantity_requested - r.quantity_delivered) > 0 and r.location_id in loc_map
    ]

    if not active_requests or not vehicles or not warehouses:
        raise ValueError("Insufficient requests, warehouses, or available vehicles to optimize.")

    # Create OR-Tools CBC Mixed-Integer Linear Programming solver
    solver = pywraplp.Solver.CreateSolver("CBC")
    if not solver:
        raise RuntimeError("OR-Tools CBC solver unavailable")

    # Decision variables:
    # x[(req_id, wh_id, veh_id)] = integer units allocated from wh via veh for req
    # y[(veh_id, wh_id, loc_id)] = binary indicator if vehicle serves (wh -> loc) trip
    x: dict[tuple[int, int, int], pywraplp.Variable] = {}
    y: dict[tuple[int, int, int], pywraplp.Variable] = {}
    edge_meta: dict[tuple[int, int, int], dict[str, Any]] = {}

    for req in active_requests:
        loc = loc_map[req.location_id]
        item = item_map.get(req.item_id)
        if not item:
            continue
        rem_demand = req.quantity_requested - req.quantity_delivered
        p_score = compute_priority_score(req, loc)
        req.priority_score = p_score

        allowed_modes = set(item.transport_modes_allowed or ["road", "water", "air"]) & set(
            loc.allowed_modes or ["road", "water", "air"]
        )
        if loc.accessibility_status == "cut_off":
            allowed_modes = allowed_modes - {"road"}

        for wh in warehouses:
            avail_stock = inv_map.get((wh.id, item.id), 0)
            if avail_stock <= 0:
                continue

            for veh in vehicles:
                if veh.transport_mode not in allowed_modes:
                    continue

                # Compatibility constraints
                if respect_compatibility:
                    if item.requires_cold_chain and not (veh.supports_cold_chain or veh.transport_mode == "air"):
                        continue
                    if item.compatibility_group == "hazmat_fuel" and not veh.supports_hazmat:
                        continue

                # Route / disruption constraints
                seg = route_lookup.get((wh.id, loc.id, veh.transport_mode))
                if seg and seg.status == "blocked":
                    continue
                if avoid_weather_risk and seg and seg.status == "flooded" and veh.transport_mode == "road":
                    # Avoid flooded roads if avoiding weather risk unless bypass is available
                    if not seg.bypass_waypoints:
                        continue

                dist_km = seg.distance_km if seg else haversine_km(wh.lat, wh.lng, loc.lat, loc.lng)
                waypoints, bypass_wp, w_risk, w_adv, mult = build_route_waypoints(
                    wh, loc, veh.transport_mode, avoid_weather_risk, weather_zones
                )
                if seg and seg.waypoints:
                    waypoints = seg.bypass_waypoints if (avoid_weather_risk and seg.status == "flooded" and seg.bypass_waypoints) else seg.waypoints
                    bypass_wp = seg.bypass_waypoints or bypass_wp

                eta_min = round((dist_km / max(veh.speed_kmh, 15.0)) * 60.0 * mult + 12.0, 1)

                max_units_weight = int(veh.capacity_kg // max(item.weight_kg_per_unit, 0.1))
                max_units_vol = int(veh.capacity_m3 // max(item.volume_m3_per_unit, 0.001))
                ub = min(rem_demand, avail_stock, max_units_weight, max_units_vol)
                if ub <= 0:
                    continue

                x[(req.id, wh.id, veh.id)] = solver.IntVar(0, ub, f"x_{req.id}_{wh.id}_{veh.id}")
                trip_key = (veh.id, wh.id, loc.id)
                if trip_key not in y:
                    y[trip_key] = solver.BoolVar(f"y_{veh.id}_{wh.id}_{loc.id}")

                edge_meta[(req.id, wh.id, veh.id)] = {
                    "dist_km": dist_km,
                    "eta_min": eta_min,
                    "priority_score": p_score,
                    "waypoints": waypoints,
                    "bypass_waypoints": bypass_wp,
                    "weather_risk": w_risk or (seg.status in ("flooded", "congested") if seg else False),
                    "weather_advisory": w_adv,
                    "route_name": seg.name if seg else f"{wh.code} → {loc.name} ({veh.transport_mode.upper()})",
                }

    if not x:
        raise ValueError("No feasible routes or compatible vehicles found for remaining requests under current constraints.")

    # Constraint 1: Demand upper bound per request
    for req in active_requests:
        rem_demand = req.quantity_requested - req.quantity_delivered
        vars_for_req = [var for (r_id, _, _), var in x.items() if r_id == req.id]
        if vars_for_req:
            solver.Add(sum(vars_for_req) <= rem_demand)

    # Constraint 2: Warehouse inventory capacity per (warehouse, item)
    for (wh_id, item_id), avail in inv_map.items():
        vars_for_wh_item = [
            var
            for (r_id, w_id, _), var in x.items()
            if w_id == wh_id and any(req.id == r_id and req.item_id == item_id for req in active_requests)
        ]
        if vars_for_wh_item:
            solver.Add(sum(vars_for_wh_item) <= avail)

    # Constraint 3: Each vehicle assigned to at most 1 primary (warehouse -> location) trip per dispatch wave
    for veh in vehicles:
        trip_vars = [var for (v_id, _, _), var in y.items() if v_id == veh.id]
        if trip_vars:
            solver.Add(sum(trip_vars) <= 1)

    # Constraint 4: Vehicle weight & volume capacity coupled to active trip y
    for (veh_id, wh_id, loc_id), y_var in y.items():
        veh = veh_map[veh_id]
        matching_x = [
            (r_id, var)
            for (r_id, w_id, v_id), var in x.items()
            if v_id == veh_id and w_id == wh_id and any(req.id == r_id and req.location_id == loc_id for req in active_requests)
        ]
        if not matching_x:
            continue
        req_lookup = {r.id: r for r in active_requests}
        solver.Add(
            sum(var * item_map[req_lookup[r_id].item_id].weight_kg_per_unit for r_id, var in matching_x)
            <= veh.capacity_kg * y_var
        )
        solver.Add(
            sum(var * item_map[req_lookup[r_id].item_id].volume_m3_per_unit for r_id, var in matching_x)
            <= veh.capacity_m3 * y_var
        )

        # Compatibility constraint: prevent hazmat_fuel mixing with food/medicine on the same vehicle trip
        if respect_compatibility:
            hazmat_vars = [
                var for r_id, var in matching_x if item_map[req_lookup[r_id].item_id].compatibility_group == "hazmat_fuel"
            ]
            consumable_vars = [
                var
                for r_id, var in matching_x
                if item_map[req_lookup[r_id].item_id].category in ("food", "water", "medicine")
            ]
            if hazmat_vars and consumable_vars:
                z_haz = solver.BoolVar(f"haz_{veh_id}_{wh_id}_{loc_id}")
                solver.Add(sum(hazmat_vars) <= 100000 * z_haz)
                solver.Add(sum(consumable_vars) <= 100000 * (1 - z_haz))

    # Objective function based on objective_mode
    objective = solver.Objective()
    for (r_id, w_id, v_id), var in x.items():
        meta = edge_meta[(r_id, w_id, v_id)]
        p_score = meta["priority_score"]
        eta = meta["eta_min"]
        dist = meta["dist_km"]
        w_pen = 18.0 if meta["weather_risk"] else 0.0

        if objective_mode == "fastest":
            raw_coeff = (p_score * 8.0) - (eta * 0.85) - (dist * 0.25) - (w_pen * 0.5)
        elif objective_mode == "max_fulfilment":
            raw_coeff = (p_score * 12.0) - (eta * 0.15) - (dist * 0.05) - (w_pen * 0.2)
        else:  # balanced
            raw_coeff = (p_score * 10.0) - (eta * 0.40) - (dist * 0.15) - (w_pen * 0.4)

        # Ensure every feasible relief delivery retains positive marginal utility over leaving demand unmet
        coeff = max(25.0, raw_coeff)
        objective.SetCoefficient(var, coeff)

    # Small trip setup penalty to avoid unnecessary fragmented trips
    for y_var in y.values():
        objective.SetCoefficient(y_var, -2.5)

    objective.SetMaximization()
    solver.SetTimeLimit(5000)
    status = solver.Solve()

    status_map = {
        pywraplp.Solver.OPTIMAL: "OPTIMAL",
        pywraplp.Solver.FEASIBLE: "FEASIBLE",
        pywraplp.Solver.INFEASIBLE: "INFEASIBLE",
        pywraplp.Solver.UNBOUNDED: "UNBOUNDED",
    }
    solver_status_str = status_map.get(status, "UNKNOWN")
    solve_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        raise ValueError(f"OR-Tools solver could not find a feasible solution (status={solver_status_str}).")

    total_demand = sum(max(0, r.quantity_requested - r.quantity_delivered) for r in active_requests)
    total_allocated = 0
    etas: list[float] = []
    total_dist = 0.0
    used_vehicles: set[int] = set()
    req_alloc_totals: dict[int, int] = {}

    plan = LogisticsPlan(
        scenario_id=scenario_id,
        name=plan_name,
        objective_mode=objective_mode,
        status="active" if commit_and_dispatch else "draft",
        solver_engine="Google OR-Tools (CBC MILP)",
        solver_status=solver_status_str,
        solve_time_ms=solve_ms,
    )
    db.add(plan)
    await db.flush()

    req_lookup = {r.id: r for r in active_requests}
    alloc_records: list[DeliveryAllocation] = []

    for (r_id, w_id, v_id), var in x.items():
        qty = int(round(var.solution_value()))
        if qty <= 0:
            continue
        req = req_lookup[r_id]
        meta = edge_meta[(r_id, w_id, v_id)]
        rem = max(1, req.quantity_requested - req.quantity_delivered)
        fulfil_pct = round(min(100.0, (qty / rem) * 100.0), 1)

        alloc = DeliveryAllocation(
            plan_id=plan.id,
            scenario_id=scenario_id,
            request_id=r_id,
            warehouse_id=w_id,
            location_id=req.location_id,
            vehicle_id=v_id,
            item_id=req.item_id,
            quantity_allocated=qty,
            route_mode=veh_map[v_id].transport_mode,
            route_name=meta["route_name"],
            route_waypoints=meta["waypoints"],
            alternative_route_waypoints=meta["bypass_waypoints"],
            distance_km=meta["dist_km"],
            estimated_time_min=meta["eta_min"],
            priority_score=meta["priority_score"],
            expected_fulfilment_pct=fulfil_pct,
            status="in_transit" if commit_and_dispatch else "scheduled",
            progress_pct=5.0 if commit_and_dispatch else 0.0,
            weather_risk_flag=meta["weather_risk"],
            weather_advisory=meta["weather_advisory"],
        )
        db.add(alloc)
        alloc_records.append(alloc)

        total_allocated += qty
        etas.append(meta["eta_min"])
        total_dist += meta["dist_km"]
        used_vehicles.add(v_id)
        req_alloc_totals[r_id] = req_alloc_totals.get(r_id, 0) + qty

    plan.total_demand_units = total_demand
    plan.total_allocated_units = total_allocated
    plan.unfulfilled_units = max(0, total_demand - total_allocated)
    plan.expected_fulfilment_rate = round((total_allocated / max(1, total_demand)) * 100.0, 1)
    plan.avg_delivery_time_min = round(sum(etas) / max(1, len(etas)), 1)
    plan.total_distance_km = round(total_dist, 1)
    plan.vehicles_used = len(used_vehicles)
    plan.summary_notes = (
        f"Solved via Google OR-Tools CBC MILP in {solve_ms} ms ({objective_mode} objective). "
        f"Allocated {total_allocated}/{total_demand} units ({plan.expected_fulfilment_rate}%) across {len(used_vehicles)} multi-modal vehicles."
    )

    if commit_and_dispatch:
        await apply_plan_dispatch(db, plan, alloc_records, wh_map, loc_map, veh_map, item_map, req_lookup)

    await db.commit()
    await db.refresh(plan)
    return {
        "plan_id": plan.id,
        "solver_status": plan.solver_status,
        "solve_time_ms": plan.solve_time_ms,
        "expected_fulfilment_rate": plan.expected_fulfilment_rate,
        "total_allocated_units": plan.total_allocated_units,
        "total_demand_units": plan.total_demand_units,
        "vehicles_used": plan.vehicles_used,
    }


async def apply_plan_dispatch(
    db: AsyncSession,
    plan: LogisticsPlan,
    allocations: list[DeliveryAllocation],
    wh_map: dict[int, Warehouse],
    loc_map: dict[int, EmergencyLocation],
    veh_map: dict[int, Vehicle],
    item_map: dict[int, SupplyItem],
    req_lookup: dict[int, EmergencyRequest],
) -> None:
    """Atomically reserve inventory, update vehicle assignments & cargo, and mark requests allocated/in_transit."""
    # Archive previous active plans for this scenario
    prev_plans = (
        await db.execute(
            select(LogisticsPlan).where(
                LogisticsPlan.scenario_id == plan.scenario_id,
                LogisticsPlan.id != plan.id,
                LogisticsPlan.status == "active",
            )
        )
    ).scalars().all()
    for pp in prev_plans:
        pp.status = "archived"

    plan.status = "active"

    # Update inventories, vehicles, requests
    inv_rows = (await db.execute(select(WarehouseInventory))).scalars().all()
    inv_by_pair = {(i.warehouse_id, i.item_id): i for i in inv_rows}

    veh_cargo: dict[int, list[dict[str, Any]]] = {}
    veh_dest: dict[int, str] = {}
    veh_origin: dict[int, tuple[float, float]] = {}

    for alloc in allocations:
        alloc.status = "in_transit"
        alloc.progress_pct = max(alloc.progress_pct, 8.0)

        inv = inv_by_pair.get((alloc.warehouse_id, alloc.item_id))
        if inv:
            allocatable = min(alloc.quantity_allocated, inv.quantity_available)
            inv.quantity_reserved += allocatable
            inv.quantity_in_transit += allocatable

        req = req_lookup.get(alloc.request_id)
        if req:
            req.quantity_allocated = min(
                req.quantity_requested, req.quantity_allocated + alloc.quantity_allocated
            )
            req.status = "in_transit"

        item = item_map.get(alloc.item_id)
        loc = loc_map.get(alloc.location_id)
        wh = wh_map.get(alloc.warehouse_id)

        veh_cargo.setdefault(alloc.vehicle_id, []).append(
            {
                "item_name": item.name if item else f"Item #{alloc.item_id}",
                "quantity": alloc.quantity_allocated,
                "unit": item.unit if item else "units",
            }
        )
        if loc:
            veh_dest[alloc.vehicle_id] = loc.name
        if wh:
            veh_origin[alloc.vehicle_id] = (wh.lat, wh.lng)

    for v_id, cargo in veh_cargo.items():
        veh = veh_map.get(v_id)
        if veh:
            veh.status = "in_transit"
            veh.cargo_summary = cargo
            veh.destination_name = veh_dest.get(v_id, "Disaster Zone")
            veh.progress_pct = 8.0
            if v_id in veh_origin:
                veh.current_lat, veh.current_lng = veh_origin[v_id]

    db.add(
        AlertLog(
            scenario_id=plan.scenario_id,
            severity="info",
            category="logistics",
            title=f"Logistics Plan Dispatched: {plan.name}",
            message=f"{len(allocations)} multi-modal deliveries dispatched across {len(veh_cargo)} vehicles (Expected fulfilment: {plan.expected_fulfilment_rate}%).",
        )
    )
