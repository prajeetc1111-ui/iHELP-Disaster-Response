from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.coordinator_agent import (
    approve_and_dispatch_mission,
    reject_mission,
    run_autonomous_coordination,
    serialize_mission,
)
from app.database import get_db
from app.models import AgentAuditLog, AgentMissionRun
from app.schemas import (
    AgentTriggerRequest,
    MissionApprovalRequest,
    MissionRejectionRequest,
)

router = APIRouter(prefix="/api/agents", tags=["multi_agent"])


@router.get("/missions")
async def list_missions(scenario_id: int | None = Query(default=None), db: AsyncSession = Depends(get_db)):
    stmt = select(AgentMissionRun).order_by(AgentMissionRun.id.desc())
    if scenario_id:
        stmt = stmt.where(AgentMissionRun.scenario_id == scenario_id)
    missions = (await db.execute(stmt)).scalars().all()
    return [await serialize_mission(db, m) for m in missions]


@router.get("/missions/{mission_id}")
async def get_mission(mission_id: int, db: AsyncSession = Depends(get_db)):
    mission = await db.get(AgentMissionRun, mission_id)
    if not mission:
        raise HTTPException(status_code=404, detail="Agent mission not found")
    return await serialize_mission(db, mission)


@router.post("/trigger", status_code=201)
async def trigger_agent_coordination(payload: AgentTriggerRequest, db: AsyncSession = Depends(get_db)):
    try:
        return await run_autonomous_coordination(
            db=db,
            scenario_id=payload.scenario_id,
            trigger_type=payload.trigger_type,
            zone_name=payload.zone_name,
            rainfall_mm_hr=payload.rainfall_mm_hr,
            wind_speed_kmh=payload.wind_speed_kmh,
            warning_message=payload.warning_message,
            timeout_seconds=payload.timeout_seconds,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/missions/{mission_id}/dispatch")
async def guarded_mission_dispatch(mission_id: int, db: AsyncSession = Depends(get_db)):
    """Strict human-in-the-loop gate: blocks dispatch if human approval has not been recorded."""
    mission = await db.get(AgentMissionRun, mission_id)
    if not mission:
        raise HTTPException(status_code=404, detail="Agent mission not found")
    if mission.human_decision != "approved":
        db.add(
            AgentAuditLog(
                mission_id=mission.id,
                scenario_id=mission.scenario_id,
                actor="Safety Gate",
                action="DISPATCH_BLOCKED",
                decision_detail="Blocked unauthorized dispatch attempt: explicit human approval is required.",
                metadata_json={"human_decision": mission.human_decision},
            )
        )
        await db.commit()
        raise HTTPException(
            status_code=403,
            detail="Dispatch blocked: explicit human approval is required before executing an autonomous relief plan.",
        )
    return await approve_and_dispatch_mission(
        db=db,
        mission_id=mission_id,
        reviewed_by=mission.reviewed_by or "Ops Commander",
        review_notes=mission.review_notes,
        dispatch_immediately=True,
    )


@router.post("/missions/{mission_id}/approve")
async def approve_mission(
    mission_id: int,
    payload: MissionApprovalRequest,
    db: AsyncSession = Depends(get_db),
):
    try:
        return await approve_and_dispatch_mission(
            db=db,
            mission_id=mission_id,
            reviewed_by=payload.reviewed_by,
            review_notes=payload.review_notes,
            dispatch_immediately=payload.dispatch_immediately,
        )
    except PermissionError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/missions/{mission_id}/reject")
async def reject_agent_mission(
    mission_id: int,
    payload: MissionRejectionRequest,
    db: AsyncSession = Depends(get_db),
):
    try:
        return await reject_mission(
            db=db,
            mission_id=mission_id,
            reviewed_by=payload.reviewed_by,
            review_notes=payload.review_notes,
        )
    except PermissionError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/audit-logs")
async def list_audit_logs(scenario_id: int | None = Query(default=None), db: AsyncSession = Depends(get_db)):
    stmt = select(AgentAuditLog).order_by(AgentAuditLog.id.desc()).limit(100)
    if scenario_id:
        stmt = stmt.where(AgentAuditLog.scenario_id == scenario_id)
    logs = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": l.id,
            "mission_id": l.mission_id,
            "scenario_id": l.scenario_id,
            "actor": l.actor,
            "action": l.action,
            "decision_detail": l.decision_detail,
            "metadata": l.metadata_json or {},
            "created_at": l.created_at.isoformat() if l.created_at else None,
        }
        for l in logs
    ]
