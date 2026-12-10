from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    AlertLog,
    DisasterScenario,
    EmergencyLocation,
    EmergencyRequest,
    SupplyItem,
)
from app.schemas import (
    EmergencyLocationCreate,
    EmergencyRequestCreate,
    EmergencyRequestUpdate,
)
from app.services.optimizer import compute_priority_score

router = APIRouter(prefix="/api", tags=["requests"])


@router.get("/locations")
async def list_locations(scenario_id: int | None = Query(default=None), db: AsyncSession = Depends(get_db)):
    stmt = select(EmergencyLocation)
    if scenario_id:
        stmt = stmt.where(EmergencyLocation.scenario_id == scenario_id)
    locs = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": l.id,
            "scenario_id": l.scenario_id,
            "name": l.name,
            "location_type": l.location_type,
            "lat": l.lat,
            "lng": l.lng,
            "population_affected": l.population_affected,
            "priority_level": l.priority_level,
            "accessibility_status": l.accessibility_status,
            "allowed_modes": l.allowed_modes,
            "notes": l.notes,
        }
        for l in locs
    ]


@router.post("/locations", status_code=201)
async def create_location(payload: EmergencyLocationCreate, db: AsyncSession = Depends(get_db)):
    sc = await db.get(DisasterScenario, payload.scenario_id)
    if not sc:
        raise HTTPException(status_code=404, detail="Scenario not found")
    loc = EmergencyLocation(**payload.model_dump())
    db.add(loc)
    await db.commit()
    await db.refresh(loc)
    return {"id": loc.id, "name": loc.name, "scenario_id": loc.scenario_id}


@router.get("/requests")
async def list_requests(scenario_id: int | None = Query(default=None), db: AsyncSession = Depends(get_db)):
    stmt = select(EmergencyRequest).order_by(EmergencyRequest.priority_score.desc(), EmergencyRequest.id.desc())
    if scenario_id:
        stmt = stmt.where(EmergencyRequest.scenario_id == scenario_id)
    reqs = (await db.execute(stmt)).scalars().all()
    locs = {l.id: l for l in (await db.execute(select(EmergencyLocation))).scalars().all()}
    items = {i.id: i for i in (await db.execute(select(SupplyItem))).scalars().all()}

    return [
        {
            "id": r.id,
            "scenario_id": r.scenario_id,
            "location_id": r.location_id,
            "location_name": locs[r.location_id].name if r.location_id in locs else f"Loc #{r.location_id}",
            "accessibility_status": locs[r.location_id].accessibility_status if r.location_id in locs else "accessible",
            "item_id": r.item_id,
            "item_name": items[r.item_id].name if r.item_id in items else f"Item #{r.item_id}",
            "item_category": items[r.item_id].category if r.item_id in items else "general",
            "unit": items[r.item_id].unit if r.item_id in items else "units",
            "quantity_requested": r.quantity_requested,
            "quantity_allocated": r.quantity_allocated,
            "quantity_delivered": r.quantity_delivered,
            "urgency": r.urgency,
            "priority_score": r.priority_score,
            "status": r.status,
            "source": r.source,
            "deadline_hours": r.deadline_hours,
            "notes": r.notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in reqs
    ]


@router.post("/requests", status_code=201)
async def create_request(payload: EmergencyRequestCreate, db: AsyncSession = Depends(get_db)):
    loc = await db.get(EmergencyLocation, payload.location_id)
    item = await db.get(SupplyItem, payload.item_id)
    if not loc or not item:
        raise HTTPException(status_code=404, detail="Location or Supply Item not found")

    req = EmergencyRequest(
        scenario_id=payload.scenario_id,
        location_id=payload.location_id,
        item_id=payload.item_id,
        quantity_requested=payload.quantity_requested,
        urgency=payload.urgency,
        deadline_hours=payload.deadline_hours,
        source=payload.source,
        notes=payload.notes,
        status="pending",
    )
    req.priority_score = compute_priority_score(req, loc)
    db.add(req)

    if payload.urgency == "critical":
        db.add(
            AlertLog(
                scenario_id=payload.scenario_id,
                severity="critical",
                category="demand",
                title=f"Critical Request: {item.name}",
                message=f"{loc.name} requested {payload.quantity_requested} {item.unit} ({payload.urgency.upper()}, {payload.deadline_hours}h SLA). Re-run OR-Tools optimization to allocate.",
            )
        )

    await db.commit()
    await db.refresh(req)
    return {"id": req.id, "priority_score": req.priority_score, "status": req.status}


@router.patch("/requests/{request_id}")
async def update_request(request_id: int, payload: EmergencyRequestUpdate, db: AsyncSession = Depends(get_db)):
    req = await db.get(EmergencyRequest, request_id)
    if not req:
        raise HTTPException(status_code=404, detail="Emergency request not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(req, k, v)
    loc = await db.get(EmergencyLocation, req.location_id)
    if loc:
        req.priority_score = compute_priority_score(req, loc)
    await db.commit()
    await db.refresh(req)
    return {"id": req.id, "status": req.status, "priority_score": req.priority_score}


@router.delete("/requests/{request_id}")
async def delete_request(request_id: int, db: AsyncSession = Depends(get_db)):
    req = await db.get(EmergencyRequest, request_id)
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    await db.delete(req)
    await db.commit()
    return {"deleted": request_id}
