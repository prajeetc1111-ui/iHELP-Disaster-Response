import asyncio
from datetime import datetime, timezone
from typing import Any
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import AsyncSessionLocal
from app.models import (
    AlertLog,
    DeliveryAllocation,
    EmergencyRequest,
    LogisticsPlan,
    Vehicle,
    WarehouseInventory,
)


class ConnectionManager:
    def __init__(self) -> None:
        self.active_connections: list[Any] = []

    async def connect(self, websocket: Any) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: Any) -> None:
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict[str, Any]) -> None:
        dead = []
        for conn in self.active_connections:
            try:
                await conn.send_json(message)
            except Exception:
                dead.append(conn)
        for d in dead:
            self.disconnect(d)


ws_manager = ConnectionManager()


class SimulationState:
    running: bool = False
    tick_count: int = 0
    speed_multiplier: float = 1.0
    _task: asyncio.Task | None = None


sim_state = SimulationState()


def interpolate_waypoints(waypoints: list[list[float]], progress_pct: float) -> tuple[float, float]:
    if not waypoints:
        return 26.15, 91.75
    if len(waypoints) == 1 or progress_pct <= 0:
        return float(waypoints[0][0]), float(waypoints[0][1])
    if progress_pct >= 100:
        return float(waypoints[-1][0]), float(waypoints[-1][1])

    total_segs = len(waypoints) - 1
    scaled = (progress_pct / 100.0) * total_segs
    idx = min(total_segs - 1, int(scaled))
    frac = scaled - idx
    lat = waypoints[idx][0] + (waypoints[idx + 1][0] - waypoints[idx][0]) * frac
    lng = waypoints[idx][1] + (waypoints[idx + 1][1] - waypoints[idx][1]) * frac
    return round(lat, 5), round(lng, 5)


async def step_simulation_tick(db: AsyncSession, progress_step: float = 18.0) -> dict[str, Any]:
    """Advance all in_transit deliveries, move vehicles along polylines, and settle completed deliveries."""
    sim_state.tick_count += 1

    allocs = (
        await db.execute(
            select(DeliveryAllocation).where(
                DeliveryAllocation.status.in_(["in_transit", "delayed"])
            )
        )
    ).scalars().all()

    veh_ids = {a.vehicle_id for a in allocs}
    vehicles = (
        await db.execute(select(Vehicle).where(Vehicle.id.in_(veh_ids))) if veh_ids else None
    )
    veh_map = {v.id: v for v in (vehicles.scalars().all() if vehicles else [])}

    req_ids = {a.request_id for a in allocs}
    reqs = (
        await db.execute(select(EmergencyRequest).where(EmergencyRequest.id.in_(req_ids))) if req_ids else None
    )
    req_map = {r.id: r for r in (reqs.scalars().all() if reqs else [])}

    invs = (await db.execute(select(WarehouseInventory))).scalars().all()
    inv_map = {(i.warehouse_id, i.item_id): i for i in invs}

    completed_now = 0
    delayed_now = 0
    moved_vehicles = []

    for alloc in allocs:
        step = progress_step
        if alloc.weather_risk_flag and alloc.route_mode == "road":
            step = progress_step * 0.55
            if alloc.progress_pct > 30 and alloc.progress_pct < 65 and alloc.status != "delayed":
                alloc.status = "delayed"
                delayed_now += 1
        elif alloc.route_mode == "air":
            step = progress_step * 1.45

        alloc.progress_pct = min(100.0, round(alloc.progress_pct + step, 1))
        wp = alloc.route_waypoints or []
        lat, lng = interpolate_waypoints(wp, alloc.progress_pct)

        veh = veh_map.get(alloc.vehicle_id)
        if veh:
            veh.current_lat = lat
            veh.current_lng = lng
            veh.progress_pct = alloc.progress_pct
            if alloc.status == "delayed":
                veh.status = "delayed"

        if alloc.progress_pct >= 100.0:
            alloc.status = "delivered"
            alloc.completed_at = datetime.now(timezone.utc)
            completed_now += 1

            # Deduct from warehouse inventory & release reservation
            inv = inv_map.get((alloc.warehouse_id, alloc.item_id))
            if inv:
                deduct = min(alloc.quantity_allocated, inv.quantity_available)
                inv.quantity_available = max(0, inv.quantity_available - deduct)
                inv.quantity_reserved = max(0, inv.quantity_reserved - deduct)
                inv.quantity_in_transit = max(0, inv.quantity_in_transit - deduct)

            # Update emergency request fulfillment
            req = req_map.get(alloc.request_id)
            if req:
                req.quantity_delivered = min(
                    req.quantity_requested, req.quantity_delivered + alloc.quantity_allocated
                )
                if req.quantity_delivered >= req.quantity_requested:
                    req.status = "fulfilled"
                else:
                    req.status = "allocated"

            # Free vehicle if all its allocations in this wave are delivered
            if veh:
                still_active = any(
                    a.vehicle_id == veh.id and a.status in ("in_transit", "delayed")
                    for a in allocs
                    if a.id != alloc.id
                )
                if not still_active:
                    veh.status = "available"
                    veh.cargo_summary = []
                    veh.destination_name = None
                    veh.progress_pct = 0.0

        if veh:
            moved_vehicles.append(
                {
                    "id": veh.id,
                    "callsign": veh.callsign,
                    "lat": veh.current_lat,
                    "lng": veh.current_lng,
                    "status": veh.status,
                    "progress_pct": veh.progress_pct,
                }
            )

    if completed_now > 0:
        db.add(
            AlertLog(
                severity="info",
                category="delivery",
                title=f"{completed_now} Relief Delivery Completed",
                message=f"Simulation tick #{sim_state.tick_count}: {completed_now} shipment(s) arrived at destination; warehouse stock & demand fulfilment updated.",
            )
        )

    # Mark active plan completed if all its allocations are delivered
    active_plans = (
        await db.execute(select(LogisticsPlan).where(LogisticsPlan.status == "active"))
    ).scalars().all()
    for p in active_plans:
        p_allocs = (
            await db.execute(select(DeliveryAllocation).where(DeliveryAllocation.plan_id == p.id))
        ).scalars().all()
        if p_allocs and all(a.status == "delivered" for a in p_allocs):
            p.status = "completed"

    await db.commit()

    payload = {
        "event": "simulation_tick",
        "tick": sim_state.tick_count,
        "running": sim_state.running,
        "completed_now": completed_now,
        "delayed_now": delayed_now,
        "active_allocations": len(allocs) - completed_now,
        "vehicles": moved_vehicles,
    }
    await ws_manager.broadcast(payload)
    return payload


async def simulation_loop() -> None:
    while sim_state.running:
        try:
            async with AsyncSessionLocal() as db:
                await step_simulation_tick(db, progress_step=14.0 * sim_state.speed_multiplier)
        except Exception:
            pass
        await asyncio.sleep(2.5)
