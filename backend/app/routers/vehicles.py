from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Organisation, Vehicle
from app.schemas import VehicleCreate, VehicleUpdate

router = APIRouter(prefix="/api/vehicles", tags=["vehicles"])


@router.get("")
async def list_vehicles(db: AsyncSession = Depends(get_db)):
    vehicles = (await db.execute(select(Vehicle).order_by(Vehicle.id.asc()))).scalars().all()
    orgs = {o.id: o for o in (await db.execute(select(Organisation))).scalars().all()}
    return [
        {
            "id": v.id,
            "organisation_id": v.organisation_id,
            "organisation_code": orgs[v.organisation_id].short_code if v.organisation_id in orgs else "ORG",
            "scenario_id": v.scenario_id,
            "home_warehouse_id": v.home_warehouse_id,
            "name": v.name,
            "callsign": v.callsign,
            "vehicle_type": v.vehicle_type,
            "transport_mode": v.transport_mode,
            "capacity_kg": v.capacity_kg,
            "capacity_m3": v.capacity_m3,
            "speed_kmh": v.speed_kmh,
            "supports_cold_chain": v.supports_cold_chain,
            "supports_hazmat": v.supports_hazmat,
            "current_lat": v.current_lat,
            "current_lng": v.current_lng,
            "destination_name": v.destination_name,
            "status": v.status,
            "progress_pct": v.progress_pct,
            "cargo_summary": v.cargo_summary or [],
        }
        for v in vehicles
    ]


@router.post("", status_code=201)
async def create_vehicle(payload: VehicleCreate, db: AsyncSession = Depends(get_db)):
    veh = Vehicle(**payload.model_dump())
    db.add(veh)
    await db.commit()
    await db.refresh(veh)
    return {"id": veh.id, "callsign": veh.callsign, "status": veh.status}


@router.patch("/{vehicle_id}")
async def update_vehicle(vehicle_id: int, payload: VehicleUpdate, db: AsyncSession = Depends(get_db)):
    veh = await db.get(Vehicle, vehicle_id)
    if not veh:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(veh, k, v)
    await db.commit()
    await db.refresh(veh)
    return {"id": veh.id, "status": veh.status}
