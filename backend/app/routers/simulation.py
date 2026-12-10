import asyncio
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.seed import reset_and_seed
from app.services.simulation import (
    sim_state,
    simulation_loop,
    step_simulation_tick,
    ws_manager,
)

router = APIRouter(tags=["simulation"])


@router.get("/api/simulation/status")
async def get_simulation_status():
    return {
        "running": sim_state.running,
        "tick_count": sim_state.tick_count,
        "speed_multiplier": sim_state.speed_multiplier,
        "connected_clients": len(ws_manager.active_connections),
    }


@router.post("/api/simulation/start")
async def start_simulation():
    if not sim_state.running:
        sim_state.running = True
        sim_state._task = asyncio.create_task(simulation_loop())
    await ws_manager.broadcast({"event": "simulation_state", "running": True, "tick": sim_state.tick_count})
    return {"running": True, "tick_count": sim_state.tick_count}


@router.post("/api/simulation/pause")
async def pause_simulation():
    sim_state.running = False
    if sim_state._task and not sim_state._task.done():
        sim_state._task.cancel()
    await ws_manager.broadcast({"event": "simulation_state", "running": False, "tick": sim_state.tick_count})
    return {"running": False, "tick_count": sim_state.tick_count}


@router.post("/api/simulation/step")
async def step_simulation(db: AsyncSession = Depends(get_db)):
    return await step_simulation_tick(db, progress_step=25.0)


@router.post("/api/simulation/reset-demo")
async def reset_demo_environment(db: AsyncSession = Depends(get_db)):
    sim_state.running = False
    sim_state.tick_count = 0
    if sim_state._task and not sim_state._task.done():
        sim_state._task.cancel()
    await reset_and_seed(db, force=True)
    await ws_manager.broadcast({"event": "demo_reset", "tick": 0})
    return {"status": "reset_complete", "tick_count": 0}


@router.websocket("/ws/live")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        await websocket.send_json(
            {"event": "connected", "running": sim_state.running, "tick": sim_state.tick_count}
        )
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)
