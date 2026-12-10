from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    AlertLog,
    EmergencyLocation,
    Organisation,
    Personnel,
    ServiceOperation,
)
from app.schemas import PersonnelAssign, PersonnelAutoAllocate, PersonnelCreate

router = APIRouter(prefix="/api/personnel", tags=["personnel"])

ROLE_FOR_SERVICE = {
    "search_and_rescue": ["rescue_worker", "firefighter", "driver"],
    "medical_assistance": ["doctor", "nurse"],
    "food_distribution": ["volunteer", "driver", "logistics_officer"],
    "shelter_management": ["volunteer", "nurse", "logistics_officer"],
    "evacuation": ["rescue_worker", "driver", "firefighter", "volunteer"],
}


@router.get("")
async def list_personnel(role: str | None = Query(default=None), db: AsyncSession = Depends(get_db)):
    stmt = select(Personnel).order_by(Personnel.id.asc())
    if role:
        stmt = stmt.where(Personnel.role == role)
    staff = (await db.execute(stmt)).scalars().all()
    orgs = {o.id: o for o in (await db.execute(select(Organisation))).scalars().all()}
    return [
        {
            "id": p.id,
            "organisation_id": p.organisation_id,
            "organisation_code": orgs[p.organisation_id].short_code if p.organisation_id in orgs else "ORG",
            "scenario_id": p.scenario_id,
            "name": p.name,
            "role": p.role,
            "skills": p.skills or [],
            "qualification": p.qualification,
            "availability": p.availability,
            "current_assignment": p.current_assignment,
            "assigned_location_id": p.assigned_location_id,
            "assigned_service_id": p.assigned_service_id,
            "location_name": p.location_name,
            "lat": p.lat,
            "lng": p.lng,
            "transport_required": p.transport_required,
            "phone": p.phone,
        }
        for p in staff
    ]


@router.post("", status_code=201)
async def create_personnel(payload: PersonnelCreate, db: AsyncSession = Depends(get_db)):
    person = Personnel(**payload.model_dump())
    db.add(person)
    await db.commit()
    await db.refresh(person)
    return {"id": person.id, "name": person.name, "role": person.role}


@router.patch("/{person_id}/assign")
async def assign_personnel(person_id: int, payload: PersonnelAssign, db: AsyncSession = Depends(get_db)):
    person = await db.get(Personnel, person_id)
    if not person:
        raise HTTPException(status_code=404, detail="Personnel record not found")

    person.availability = payload.availability
    person.current_assignment = payload.current_assignment
    person.assigned_location_id = payload.assigned_location_id
    person.assigned_service_id = payload.assigned_service_id

    if payload.assigned_location_id:
        loc = await db.get(EmergencyLocation, payload.assigned_location_id)
        if loc:
            person.location_name = loc.name
            person.lat = loc.lat
            person.lng = loc.lng

    if payload.assigned_service_id:
        svc = await db.get(ServiceOperation, payload.assigned_service_id)
        if svc:
            ids = list(svc.allocated_personnel_ids or [])
            if person.id not in ids:
                ids.append(person.id)
                svc.allocated_personnel_ids = ids

    await db.commit()
    return {"id": person.id, "availability": person.availability, "current_assignment": person.current_assignment}


@router.post("/auto-allocate")
async def auto_allocate_personnel(payload: PersonnelAutoAllocate, db: AsyncSession = Depends(get_db)):
    """Allocate available personnel to highest-priority understaffed service operations matching skills & roles."""
    stmt = select(ServiceOperation).where(
        ServiceOperation.scenario_id == payload.scenario_id,
        ServiceOperation.status.in_(["active", "planned"]),
    ).order_by(ServiceOperation.priority.desc())
    if payload.service_id:
        stmt = stmt.where(ServiceOperation.id == payload.service_id)
    services = (await db.execute(stmt)).scalars().all()
    locs = {l.id: l for l in (await db.execute(select(EmergencyLocation))).scalars().all()}
    avail_staff = (
        await db.execute(select(Personnel).where(Personnel.availability == "available"))
    ).scalars().all()

    assignments = []
    used_ids: set[int] = set()

    for svc in services:
        current_ids = list(svc.allocated_personnel_ids or [])
        needed = max(0, svc.required_personnel_count - len(current_ids))
        if needed == 0:
            continue
        preferred_roles = ROLE_FOR_SERVICE.get(svc.service_type, ["volunteer"])
        loc = locs.get(svc.location_id)

        # Rank available personnel by role match
        candidates = [p for p in avail_staff if p.id not in used_ids]
        candidates.sort(key=lambda p: (0 if p.role in preferred_roles else 1, preferred_roles.index(p.role) if p.role in preferred_roles else 99))

        for cand in candidates[:needed]:
            cand.availability = "deployed"
            cand.current_assignment = svc.name
            cand.assigned_location_id = svc.location_id
            cand.assigned_service_id = svc.id
            if loc:
                cand.location_name = loc.name
                cand.lat = loc.lat
                cand.lng = loc.lng
            current_ids.append(cand.id)
            used_ids.add(cand.id)
            assignments.append(
                {
                    "personnel_id": cand.id,
                    "name": cand.name,
                    "role": cand.role,
                    "service": svc.name,
                    "location": loc.name if loc else "",
                }
            )
        svc.allocated_personnel_ids = current_ids
        if svc.status == "planned" and current_ids:
            svc.status = "active"

    if assignments:
        db.add(
            AlertLog(
                scenario_id=payload.scenario_id,
                severity="info",
                category="personnel",
                title=f"Auto-Allocated {len(assignments)} Personnel",
                message=f"Skill-based allocator deployed {len(assignments)} responders to high-priority field operations.",
            )
        )

    await db.commit()
    return {"allocated_count": len(assignments), "assignments": assignments}
