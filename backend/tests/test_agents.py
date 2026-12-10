import asyncio
import os
import sys
import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_ihelp_agents.db"
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.agents.base import AgentOutput, run_agent_with_resilience  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    if os.path.exists("test_ihelp_agents.db"):
        os.remove("test_ihelp_agents.db")
    with TestClient(app) as c:
        yield c
    if os.path.exists("test_ihelp_agents.db"):
        os.remove("test_ihelp_agents.db")


def test_agent_retry_and_timeout_resilience():
    attempts = {"n": 0}

    async def flaky_agent():
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("Transient sensor glitch")
        return AgentOutput(
            agent_name="Weather Agent",
            agent_role="Test",
            status="completed",
            findings=["Recovered on retry"],
            decisions=["Proceed"],
        )

    res = asyncio.run(run_agent_with_resilience("Weather Agent", "Test", flaky_agent, timeout_seconds=2.0, max_retries=2))
    assert res.status == "retried"
    assert res.retry_count == 1

    async def slow_agent():
        await asyncio.sleep(0.4)
        return AgentOutput(agent_name="Slow Agent", agent_role="Test", status="completed")

    timeout_res = asyncio.run(run_agent_with_resilience("Slow Agent", "Test", slow_agent, timeout_seconds=0.05, max_retries=0))
    assert timeout_res.status == "timed_out"
    assert timeout_res.error_message is not None


def test_full_flood_multi_agent_acceptance_workflow(client: TestClient):
    # 1. Create & launch a fresh flood scenario with affected population & location (zero pre-existing requests so Demand Agent synthesizes them!)
    orgs = client.get("/api/organisations").json()
    sc_res = client.post(
        "/api/scenarios",
        json={
            "name": "Acceptance Flood Crisis 2026",
            "disaster_type": "flood",
            "severity": "critical",
            "region_name": "Dibrugarh Floodplain",
            "center_lat": 27.4728,
            "center_lng": 94.9120,
            "radius_km": 30.0,
            "affected_population": 40000,
            "participating_org_ids": [orgs[0]["id"], orgs[1]["id"]],
            "description": "Acceptance test flood scenario.",
            "launch_immediately": True,
            "locations": [
                {
                    "name": "Dibrugarh Medical College Camp",
                    "location_type": "hospital",
                    "lat": 27.48,
                    "lng": 94.92,
                    "population_affected": 18000,
                    "priority_level": 5,
                    "accessibility_status": "restricted",
                    "allowed_modes": ["road", "water", "air"],
                }
            ],
            "supplies_needed": [],
            "warehouses": [],
        },
    )
    assert sc_res.status_code == 201
    sc_id = sc_res.json()["id"]

    # 2. Trigger an incoming flood warning explicitly to verify automatic 6-agent execution
    trig = client.post(
        "/api/agents/trigger",
        json={
            "scenario_id": sc_id,
            "trigger_type": "flood_warning",
            "rainfall_mm_hr": 74.0,
            "wind_speed_kmh": 54.0,
            "warning_message": "Severe flood crest approaching Dibrugarh Medical College Camp.",
        },
    )
    assert trig.status_code == 201
    mission = trig.json()
    mission_id = mission["id"]
    plan_id = mission["logistics_plan_id"]

    # Verify all 6 agents executed & exchanged structured messages
    assert len(mission["steps"]) == 6
    expected_agents = [
        "Weather Agent",
        "Demand Agent",
        "Supply Agent",
        "Vehicle Agent",
        "Route Agent",
        "Coordinator Agent",
    ]
    assert [s["agent_name"] for s in mission["steps"]] == expected_agents
    for s in mission["steps"]:
        assert s["status"] == "completed"
        assert s["execution_time_ms"] >= 0
        assert len(s["findings"]) >= 1
        assert len(s["decisions"]) >= 1

    assert len(mission["agent_messages"]) >= 6
    assert mission["status"] == "awaiting_approval"
    assert mission["human_decision"] == "pending"
    assert plan_id is not None
    assert len(mission["proposed_plan"]["allocations"]) >= 1

    # 3. Verify dispatch is strictly BLOCKED without human approval (both agent gate & logistics plan endpoint)
    blocked_agent_disp = client.post(f"/api/agents/missions/{mission_id}/dispatch")
    assert blocked_agent_disp.status_code == 403

    blocked_plan_disp = client.post(f"/api/logistics/plans/{plan_id}/dispatch")
    assert blocked_plan_disp.status_code == 403

    # 4. Snapshot warehouse inventory & demand before approval
    wh_before = client.get("/api/warehouses").json()
    stock_before = {
        (w["id"], inv["item_id"]): inv["quantity_available"]
        for w in wh_before
        for inv in w["inventory"]
    }
    reqs_before = client.get(f"/api/requests?scenario_id={sc_id}").json()
    delivered_before = sum(r["quantity_delivered"] for r in reqs_before)

    # 5. Approve & Dispatch via Human Commander
    approve = client.post(
        f"/api/agents/missions/{mission_id}/approve",
        json={
            "reviewed_by": "Commander A. Sen",
            "review_notes": "Verified flood routes and approved immediate dispatch.",
            "dispatch_immediately": True,
        },
    )
    assert approve.status_code == 200
    approved_mission = approve.json()
    assert approved_mission["human_decision"] == "approved"
    assert approved_mission["status"] == "approved_dispatched"
    assert all(d["status"] in ("in_transit", "delayed") for d in approved_mission["live_deliveries"])

    # 6. Step simulation until all mission deliveries complete & settle inventory
    for _ in range(10):
        client.post("/api/simulation/step")
        curr = client.get(f"/api/agents/missions/{mission_id}").json()
        if curr["status"] == "completed":
            break

    final_mission = client.get(f"/api/agents/missions/{mission_id}").json()
    assert final_mission["status"] == "completed"
    assert all(d["status"] == "delivered" for d in final_mission["live_deliveries"])

    # 7. Verify inventory & demand actually updated from completed deliveries
    wh_after = client.get("/api/warehouses").json()
    stock_after = {
        (w["id"], inv["item_id"]): inv["quantity_available"]
        for w in wh_after
        for inv in w["inventory"]
    }
    assert sum(stock_after.values()) < sum(stock_before.values())

    reqs_after = client.get(f"/api/requests?scenario_id={sc_id}").json()
    delivered_after = sum(r["quantity_delivered"] for r in reqs_after)
    assert delivered_after > delivered_before

    # 8. Verify audit trail recorded every phase including blocked attempt & human approval
    actions = [a["action"] for a in final_mission["audit_logs"]]
    assert "MISSION_TRIGGERED" in actions
    assert "DISPATCH_BLOCKED" in actions
    assert "HUMAN_APPROVED" in actions
    assert "DISPATCH_EXECUTED" in actions


def test_mission_rejection_workflow(client: TestClient):
    trig = client.post(
        "/api/agents/trigger",
        json={"scenario_id": 1, "trigger_type": "manual_command"},
    )
    assert trig.status_code == 201
    mission = trig.json()
    mid = mission["id"]

    rej = client.post(
        f"/api/agents/missions/{mid}/reject",
        json={"reviewed_by": "Ops Lead", "review_notes": "Hold dispatch pending local bridge check."},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"
    assert rej.json()["human_decision"] == "rejected"

    # Attempting to approve or dispatch a rejected mission must fail
    post_rej_disp = client.post(f"/api/agents/missions/{mid}/dispatch")
    assert post_rej_disp.status_code == 403
