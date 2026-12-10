from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import AIConfig
from app.schemas import AIConfigUpdate, DecisionSupportQuery
from app.services.nlp_ai import generate_decision_support

router = APIRouter(prefix="/api/ai", tags=["ai"])


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "****"
    return f"{key[:4]}...{key[-4:]}"


@router.get("/config")
async def get_ai_config(db: AsyncSession = Depends(get_db)):
    cfg = (await db.execute(select(AIConfig))).scalars().first()
    if not cfg:
        cfg = AIConfig()
        db.add(cfg)
        await db.commit()
        await db.refresh(cfg)
    return {
        "provider": cfg.provider,
        "model_name": cfg.model_name,
        "has_api_key": bool(cfg.api_key),
        "api_key_masked": mask_key(cfg.api_key),
        "temperature": cfg.temperature,
        "auto_classify_social": cfg.auto_classify_social,
        "auto_route_advisory": cfg.auto_route_advisory,
    }


@router.put("/config")
async def update_ai_config(payload: AIConfigUpdate, db: AsyncSession = Depends(get_db)):
    cfg = (await db.execute(select(AIConfig))).scalars().first()
    if not cfg:
        cfg = AIConfig()
        db.add(cfg)
    cfg.provider = payload.provider
    cfg.model_name = payload.model_name
    if payload.api_key is not None:
        cfg.api_key = payload.api_key.strip()
    cfg.temperature = payload.temperature
    cfg.auto_classify_social = payload.auto_classify_social
    cfg.auto_route_advisory = payload.auto_route_advisory
    await db.commit()
    await db.refresh(cfg)
    return {
        "provider": cfg.provider,
        "model_name": cfg.model_name,
        "has_api_key": bool(cfg.api_key),
        "api_key_masked": mask_key(cfg.api_key),
        "temperature": cfg.temperature,
        "auto_classify_social": cfg.auto_classify_social,
        "auto_route_advisory": cfg.auto_route_advisory,
    }


@router.post("/decision-support")
async def ask_decision_support(payload: DecisionSupportQuery, db: AsyncSession = Depends(get_db)):
    try:
        return await generate_decision_support(db, payload.scenario_id, payload.question)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
