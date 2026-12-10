import os
import sys
import pytest
from fastapi.testclient import TestClient

# Use isolated test DB
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_ihelp.db"
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.config import Settings, normalize_database_url  # noqa: E402
from app.main import app  # noqa: E402


def test_render_config_normalization():
    assert (
        normalize_database_url("postgres://user:pass@dpg-123.render.com:5432/ihelp?sslmode=require")
        == "postgresql+asyncpg://user:pass@dpg-123.render.com:5432/ihelp?ssl=require"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host:5432/ihelp")
        == "postgresql+asyncpg://user:pass@host:5432/ihelp"
    )
    cfg = Settings(
        CORS_ORIGINS="https://custom.example.com/,http://localhost:5173",
        FRONTEND_URL="ihelp-frontend.onrender.com",
    )
    assert cfg.get_cors_origins() == [
        "https://custom.example.com",
        "http://localhost:5173",
        "https://ihelp-frontend.onrender.com",
    ]


@pytest.fixture(scope="module")
def client():
    if os.path.exists("test_ihelp.db"):
        os.remove("test_ihelp.db")
    with TestClient(app) as c:
        yield c
    if os.path.exists("test_ihelp.db"):
        os.remove("test_ihelp.db")


def test_health_and_dashboard(client: TestClient):
    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["status"] == "operational"

    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "operational"

    ov = client.get("/api/dashboard/overview")
    assert ov.status_code == 200
    data = ov.json()
    assert data["kpis"]["active_scenarios"] >= 1
    assert data["kpis"]["total_affected_population"] > 100000
    assert data["kpis"]["available_supplies"] > 0
    assert len(data["map_summary"]["warehouses"]) >= 4


def test_ortools_optimization_and_dispatch(client: TestClient):
    # Add a new critical request for Kampur Shelter
    locs = client.get("/api/locations?scenario_id=1").json()
    items = client.get("/api/items").json()
    req_res = client.post(
        "/api/requests",
        json={
            "scenario_id": 1,
            "location_id": locs[0]["id"],
            "item_id": items[0]["id"],
            "quantity_requested": 100,
            "urgency": "critical",
            "deadline_hours": 4,
            "source": "manual",
        },
    )
    assert req_res.status_code == 201

    # Run OR-Tools optimizer (fastest mode, draft)
    opt_res = client.post(
        "/api/logistics/optimize",
        json={
            "scenario_id": 1,
            "plan_name": "Test Wave-2 Fastest",
            "objective_mode": "fastest",
            "avoid_weather_risk": True,
            "respect_compatibility": True,
            "commit_and_dispatch": False,
        },
    )
    assert opt_res.status_code == 200
    opt_data = opt_res.json()
    assert opt_data["solver_status"] in ("OPTIMAL", "FEASIBLE")
    assert opt_data["total_allocated_units"] > 0

    # Dispatch plan
    disp = client.post(f"/api/logistics/plans/{opt_data['plan_id']}/dispatch")
    assert disp.status_code == 200
    assert disp.json()["status"] == "dispatched"


def test_simulation_tick_and_delivery_completion(client: TestClient):
    for _ in range(7):
        step = client.post("/api/simulation/step")
        assert step.status_code == 200
    ov = client.get("/api/dashboard/overview").json()
    assert ov["kpis"]["deliveries_completed"] >= 1


def test_social_nlp_weather_personnel_inventory_reports(client: TestClient):
    # Social submit + verify -> create request
    soc = client.post(
        "/api/social/submit",
        json={
            "scenario_id": 1,
            "author_handle": "@field_medic_test",
            "raw_text": "Floodwater rising fast at Kampur Town Flood Shelter, families need drinking water and medicine urgently!",
            "image_label": "flooded_street.jpg",
        },
    )
    assert soc.status_code == 201
    rep = soc.json()
    assert "water" in rep["detected_needs"]
    assert rep["incident_category"] == "flood"

    ver = client.post(
        f"/api/social/{rep['id']}/verify",
        json={"verification_status": "verified", "create_emergency_request": True, "quantity_requested": 50},
    )
    assert ver.status_code == 200
    assert ver.json()["linked_request_id"] is not None

    # Weather simulate shift
    w_res = client.post(
        "/api/weather/simulate-shift",
        json={"scenario_id": 1, "intensity_delta_mm": 20.0, "wind_delta_kmh": 10.0},
    )
    assert w_res.status_code == 200

    # Personnel auto allocate
    p_res = client.post("/api/personnel/auto-allocate", json={"scenario_id": 1})
    assert p_res.status_code == 200

    # Inventory transfer
    whs = client.get("/api/warehouses").json()
    items = client.get("/api/items").json()
    tr = client.post(
        "/api/inventory/transfer",
        json={
            "source_warehouse_id": whs[0]["id"],
            "target_warehouse_id": whs[3]["id"],
            "item_id": items[0]["id"],
            "quantity": 10,
        },
    )
    assert tr.status_code == 200

    # Reports JSON, CSV, PDF
    assert client.get("/api/reports/summary?scenario_id=1").status_code == 200
    csv_r = client.get("/api/reports/export/csv?scenario_id=1")
    assert csv_r.status_code == 200
    assert "iHELP Operational Logistics Report" in csv_r.text
    pdf_r = client.get("/api/reports/export/pdf?scenario_id=1")
    assert pdf_r.status_code == 200
    assert pdf_r.content.startswith(b"%PDF")

    # AI decision support
    ai_r = client.post("/api/ai/decision-support", json={"scenario_id": 1, "question": "What should we prioritize?"})
    assert ai_r.status_code == 200
    assert len(ai_r.json()["recommendations"]) >= 1
