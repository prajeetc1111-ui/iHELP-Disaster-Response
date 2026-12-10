from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    EmergencyLocation,
    Personnel,
    ServiceOperation,
    Vehicle,
)
from app.schemas import ServiceOperationCreate, ServiceOperationUpdate

router = APIRouter(prefix="/api/services", tags=["services"])


@router.get("")
async def list_services(scenario_id: int | None = Query(default=None), db: AsyncSession = Depends(get_db)):
    stmt = select(ServiceOperation).order_by(ServiceOperation.priority.desc(), ServiceOperation.id.asc())
    if scenario_id:
        stmt = stmt.where(ServiceOperation.scenario_id == scenario_id)
    services = (await db.execute(stmt)).scalars().all()
    locs = {l.id: l for l in (await db.execute(select(EmergencyLocation))).scalars().all()}
    staff = {p.id: p for p in (await db.execute(select(Personnel))).scalars().all()}
    vehs = {v.id: v for v in (await db.execute(select(Vehicle))).scalars().all()}

    return [
        {
            "id": s.id,
            "scenario_id": s.scenario_id,
            "location_id": s.location_id,
            "location_name": locs[s.location_id].name if s.location_id in locs else "",
            "service_type": s.service_type,
            "name": s.name,
            "status": s.status,
            "priority": s.priority,
            "target_beneficiaries": s.target_beneficiaries,
            "beneficiaries_served": s.beneficiaries_served,
            "required_personnel_count": s.required_personnel_count,
            "allocated_personnel_ids": s.allocated_personnel_ids or [],
            "allocated_personnel": [
                {"id": pid, "name": staff[pid].name, "role": staff[pid].role}
                for pid in (s.allocated_personnel_ids or [])
                if pid in staff
            ],
            "allocated_supplies": s.allocated_supplies or [],
            "allocated_vehicle_ids": s.allocated_vehicle_ids or [],
            "allocated_vehicles": [
                {"id": vid, "callsign": vehs[vid].callsign, "type": vehs[vid].vehicle_type}
                for vid in (s.allocated_vehicle_ids or [])
                if vid in vehs
            ],
            "notes": s.notes,
        }
        for s in services
    ]


@router.post("", status_code=201)
async def create_service(payload: ServiceOperationCreate, db: AsyncSession = Depends(get_db)):
    svc = ServiceOperation(**payload.model_dump())
    db.add(svc)
    await db.flush()
    for pid in payload.allocated_personnel_ids:
        p = await db.get(Personnel, pid)
        if p:
            p.availability = "deployed"
            p.current_assignment = svc.name
            p.assigned_service_id = svc.id
            p.assigned_location_id = svc.location_id
    await db.commit()
    await db.refresh(svc)
    return {"id": svc.id, "name": svc.name, "status": svc.status}


@router.patch("/{service_id}")
async def update_service(service_id: int, payload: ServiceOperationUpdate, db: AsyncSession = Depends(get_db)):
    svc = await db.get(ServiceOperation, service_id)
    if not svc:
        raise HTTPException(status_code=404, detail="Service operation not found")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(svc, k, v)
    if "allocated_personnel_ids" in data:
        for pid in data["allocated_personnel_ids"] or []:
            p = await db.get(Personnel, pid)
            if p:
                p.availability = "deployed"
                p.current_assignment = svc.name
                p.assigned_service_id = svc.id
                p.assigned_location_id = svc.location_id
    await db.commit()
    return {"id": svc.id, "status": svc.status, "beneficiaries_served": svc.beneficiaries_served}
