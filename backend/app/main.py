from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import AsyncSessionLocal, engine, init_db
from app.routers import (
    agents,
    ai,
    dashboard,
    inventory,
    logistics,
    personnel,
    reports,
    requests,
    scenarios,
    services,
    simulation,
    social,
    vehicles,
    weather,
)
from app.seed import reset_and_seed

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    async with AsyncSessionLocal() as db:
        await reset_and_seed(db, force=False)
    yield
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Intelligent Holistic Emergency Logistics Platform API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_cors_origins(),
    allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in [
    agents.router,
    dashboard.router,
    scenarios.router,
    requests.router,
    logistics.router,
    vehicles.router,
    social.router,
    weather.router,
    personnel.router,
    inventory.router,
    services.router,
    simulation.router,
    reports.router,
    ai.router,
]:
    app.include_router(router)


@app.get("/")
async def root_status():
    return {
        "status": "operational",
        "service": "iHELP Command Backend",
        "version": settings.APP_VERSION,
        "health": "/api/health",
        "docs": "/docs",
    }


@app.get("/api/health")
async def health_check():
    return {
        "status": "operational",
        "service": "iHELP Command Backend",
        "version": settings.APP_VERSION,
        "demo_mode": settings.DEMO_MODE,
        "database_driver": settings.normalized_database_url.split(":")[0],
    }
