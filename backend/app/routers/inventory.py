from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import (
    AlertLog,
    Organisation,
    SupplyItem,
    Warehouse,
    WarehouseInventory,
)
from app.schemas import (
    InventoryAdjust,
    InventoryTransfer,
    OrganisationCreate,
    WarehouseCreate,
)

router = APIRouter(prefix="/api", tags=["inventory_organisations"])


@router.get("/organisations")
async def list_organisations(db: AsyncSession = Depends(get_db)):
    orgs = (await db.execute(select(Organisation).order_by(Organisation.id.asc()))).scalars().all()
    whs = (await db.execute(select(Warehouse))).scalars().all()
    return [
        {
            "id": o.id,
            "name": o.name,
            "short_code": o.short_code,
            "org_type": o.org_type,
            "contact_email": o.contact_email,
            "phone": o.phone,
            "headquarters": o.headquarters,
            "color": o.color,
            "notes": o.notes,
            "warehouse_count": sum(1 for w in whs if w.organisation_id == o.id),
        }
        for o in orgs
    ]


@router.post("/organisations", status_code=201)
async def create_organisation(payload: OrganisationCreate, db: AsyncSession = Depends(get_db)):
    existing = (
        await db.execute(select(Organisation).where(Organisation.name == payload.name))
    ).scalars().first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Organisation '{payload.name}' already exists.")
    org = Organisation(**payload.model_dump())
    db.add(org)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Organisation already exists.")
    await db.refresh(org)
    return {"id": org.id, "name": org.name, "short_code": org.short_code}


@router.get("/items")
async def list_supply_items(db: AsyncSession = Depends(get_db)):
    items = (await db.execute(select(SupplyItem).order_by(SupplyItem.id.asc()))).scalars().all()
    return [
        {
            "id": i.id,
            "sku": i.sku,
            "name": i.name,
            "category": i.category,
            "unit": i.unit,
            "weight_kg_per_unit": i.weight_kg_per_unit,
            "volume_m3_per_unit": i.volume_m3_per_unit,
            "is_consumable": i.is_consumable,
            "is_reusable": i.is_reusable,
            "compatibility_group": i.compatibility_group,
            "requires_cold_chain": i.requires_cold_chain,
            "transport_modes_allowed": i.transport_modes_allowed,
            "description": i.description,
        }
        for i in items
    ]


@router.get("/warehouses")
async def list_warehouses(db: AsyncSession = Depends(get_db)):
    whs = (await db.execute(select(Warehouse).order_by(Warehouse.id.asc()))).scalars().all()
    orgs = {o.id: o for o in (await db.execute(select(Organisation))).scalars().all()}
    invs = (await db.execute(select(WarehouseInventory))).scalars().all()
    items = {i.id: i for i in (await db.execute(select(SupplyItem))).scalars().all()}

    res = []
    for w in whs:
        w_invs = [inv for inv in invs if inv.warehouse_id == w.id]
        res.append(
            {
                "id": w.id,
                "scenario_id": w.scenario_id,
                "organisation_id": w.organisation_id,
                "organisation_name": orgs[w.organisation_id].name if w.organisation_id in orgs else "",
                "organisation_code": orgs[w.organisation_id].short_code if w.organisation_id in orgs else "",
                "name": w.name,
                "code": w.code,
                "lat": w.lat,
                "lng": w.lng,
                "capacity_tons": w.capacity_tons,
                "status": w.status,
                "address": w.address,
                "total_units_available": sum(x.quantity_available for x in w_invs),
                "total_units_reserved": sum(x.quantity_reserved for x in w_invs),
                "inventory": [
                    {
                        "id": x.id,
                        "item_id": x.item_id,
                        "sku": items[x.item_id].sku if x.item_id in items else "",
                        "item_name": items[x.item_id].name if x.item_id in items else "",
                        "category": items[x.item_id].category if x.item_id in items else "",
                        "unit": items[x.item_id].unit if x.item_id in items else "",
                        "is_consumable": items[x.item_id].is_consumable if x.item_id in items else True,
                        "is_reusable": items[x.item_id].is_reusable if x.item_id in items else False,
                        "quantity_available": x.quantity_available,
                        "quantity_reserved": x.quantity_reserved,
                        "quantity_in_transit": x.quantity_in_transit,
                        "reorder_threshold": x.reorder_threshold,
                        "low_stock": x.quantity_available <= x.reorder_threshold,
                    }
                    for x in w_invs
                ],
            }
        )
    return res


@router.post("/warehouses", status_code=201)
async def create_warehouse(payload: WarehouseCreate, db: AsyncSession = Depends(get_db)):
    existing = (await db.execute(select(Warehouse).where(Warehouse.code == payload.code))).scalars().first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Warehouse code '{payload.code}' already exists.")
    wh = Warehouse(**payload.model_dump())
    db.add(wh)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Warehouse code already exists.")
    await db.refresh(wh)
    return {"id": wh.id, "name": wh.name, "code": wh.code}


@router.post("/inventory/adjust")
async def adjust_inventory(payload: InventoryAdjust, db: AsyncSession = Depends(get_db)):
    inv = (
        await db.execute(
            select(WarehouseInventory).where(
                WarehouseInventory.warehouse_id == payload.warehouse_id,
                WarehouseInventory.item_id == payload.item_id,
            )
        )
    ).scalars().first()
    if not inv:
        inv = WarehouseInventory(
            warehouse_id=payload.warehouse_id,
            item_id=payload.item_id,
            quantity_available=max(0, payload.delta_available),
            quantity_reserved=max(0, payload.delta_reserved),
            reorder_threshold=payload.reorder_threshold or 50,
        )
        db.add(inv)
    else:
        inv.quantity_available = max(0, inv.quantity_available + payload.delta_available)
        inv.quantity_reserved = max(0, min(inv.quantity_available, inv.quantity_reserved + payload.delta_reserved))
        if payload.reorder_threshold is not None:
            inv.reorder_threshold = payload.reorder_threshold
    await db.commit()
    return {
        "warehouse_id": payload.warehouse_id,
        "item_id": payload.item_id,
        "quantity_available": inv.quantity_available,
        "quantity_reserved": inv.quantity_reserved,
    }


@router.post("/inventory/transfer")
async def transfer_inventory(payload: InventoryTransfer, db: AsyncSession = Depends(get_db)):
    if payload.source_warehouse_id == payload.target_warehouse_id:
        raise HTTPException(status_code=400, detail="Source and target warehouses must differ")

    src = (
        await db.execute(
            select(WarehouseInventory).where(
                WarehouseInventory.warehouse_id == payload.source_warehouse_id,
                WarehouseInventory.item_id == payload.item_id,
            )
        )
    ).scalars().first()
    if not src or (src.quantity_available - src.quantity_reserved) < payload.quantity:
        raise HTTPException(status_code=400, detail="Insufficient unreserved stock in source warehouse")

    dst = (
        await db.execute(
            select(WarehouseInventory).where(
                WarehouseInventory.warehouse_id == payload.target_warehouse_id,
                WarehouseInventory.item_id == payload.item_id,
            )
        )
    ).scalars().first()

    src.quantity_available -= payload.quantity
    if not dst:
        dst = WarehouseInventory(
            warehouse_id=payload.target_warehouse_id,
            item_id=payload.item_id,
            quantity_available=payload.quantity,
            reorder_threshold=50,
        )
        db.add(dst)
    else:
        dst.quantity_available += payload.quantity

    src_wh = await db.get(Warehouse, payload.source_warehouse_id)
    dst_wh = await db.get(Warehouse, payload.target_warehouse_id)
    item = await db.get(SupplyItem, payload.item_id)
    db.add(
        AlertLog(
            severity="info",
            category="inventory",
            title=f"Inter-Warehouse Transfer: {item.name if item else 'Supply'}",
            message=f"Transferred {payload.quantity} units from {src_wh.code if src_wh else ''} to {dst_wh.code if dst_wh else ''}.",
        )
    )
    await db.commit()
    return {"status": "transferred", "quantity": payload.quantity}
