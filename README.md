# iHELP — Intelligent Holistic Emergency Logistics Platform

An enterprise-grade, AI-assisted humanitarian disaster-response and emergency logistics platform combining a **six-agent autonomous coordination pipeline**, **Google OR-Tools** multi-modal MILP optimisation, real-time **WebSocket** fleet simulation, interactive **Leaflet** geospatial mapping, **Recharts** analytics, simulated social media NLP/image triage, weather-disruption routing, personnel allocation, multi-agency inventory, and PDF/CSV reporting.

---

## Project Overview

**iHELP** provides disaster command teams with a unified operational workspace to turn incoming flood warnings, emergency requests, and field intelligence into mathematically optimised, constraint-checked relief plans. All 10 operational modules and the **Agent Command Center** share a single relational SQLAlchemy data model so every request, inventory reservation, vehicle dispatch, weather disruption, and delivery completion updates system-wide state in real time.

---

## Problem Statement

During rapid-onset disasters such as riverine monsoon floods, emergency logistics teams face fragmented data silos across weather advisories, shelter requests, warehouse stockpiles, multi-modal vehicles (trucks, rescue boats, helicopters), and damaged road networks. Manual spreadsheet coordination causes delayed deliveries to cut-off zones, incompatible cargo loading (e.g., cold-chain medical supplies or hazmat fuel), and poor visibility into inventory consumption. iHELP solves this by combining autonomous multi-agent situation analysis with deterministic OR-Tools optimisation under strict human-in-the-loop dispatch control.

---

## Key Features

1. **Overview Command Dashboard**: Real-time KPIs (active scenarios, affected population, pending requests, available supplies, active vehicles, personnel availability, completed/delayed deliveries, critical alerts, weather disruptions), operational map, alert feed, and supply-vs-demand charts.
2. **Agent Command Center**: Six autonomous specialist/coordinator agents executing asynchronously on live database records with inter-agent message exchange, execution timeline, human approval/rejection safety gate, live delivery tracking, and immutable audit trail.
3. **Disaster Scenario Generation**: Interactive Leaflet map epicenter & site builder supporting Flood, Earthquake, Wildfire, and Cyclone scenarios with affected population, emergency locations, required supplies, warehouses, and participating agencies.
4. **Google OR-Tools Optimisation Engine**: Mixed-Integer Linear Programming (`CBC`) solver supporting multi-commodity, multi-modal (`road`, `water`, `air`), weight/volume capacity, cold-chain/hazmat compatibility, cut-off zone restrictions, weather avoidance, and side-by-side plan comparison (`balanced`, `fastest`, `max_fulfilment`).
5. **Logistics Dashboard & Live Map**: Interactive geospatial view of disaster zones, warehouses, hospitals, shelters, relief camps, multi-modal vehicles, blocked roads, elevated bypass corridors, and WebSocket-driven simulated vehicle movement.
6. **Social Media Intelligence (Simulated Feed)**: NLP need extraction (`food`, `water`, `medicine`, `shelter`, `rescue`), incident categorisation (`flood`, `fire`, `injury`, `building_collapse`, `road_block`), TF-IDF duplicate detection, credibility scoring, image classification, and one-click conversion into emergency requests.
7. **Weather Analytics & Rerouting**: Sector conditions, 6-hour rainfall/wind forecasts, storm surge simulation, and automated bypass route advisories.
8. **Personnel Management**: Roster of doctors, nurses, firefighters, rescue workers, volunteers, drivers, and logistics officers with manual assignment and skill/priority-based auto-allocation.
9. **Organisations & Inventory Management**: Multi-agency profiles, warehouse stock tracking (consumable vs. reusable, available, reserved, in-transit), reorder alerts, stock adjustments, and inter-warehouse transfers.
10. **Service Planning & Reporting**: Coordination of Search & Rescue, Evacuation, Food Distribution, Medical Assistance, and Shelter Management, plus downloadable **CSV** and **PDF** operational reports.

---

## Six-Agent Architecture

When a flood warning or emergency scenario triggers coordination (`POST /api/agents/trigger` or scenario launch), the **Coordinator Agent** orchestrates five domain agents asynchronously in two parallel phases before synthesising a draft relief plan that **requires explicit human approval before dispatch**:

```mermaid
flowchart TD
    T["Flood Warning / Scenario Launch"] --> P1
    subgraph P1["Phase 1: Parallel Situation Analysis"]
        WA["1. Weather Agent\n(Flood Zones & Road Hazards)"]
        DA["2. Demand Agent\n(Population Needs & Cut-Off Sites)"]
    end
    P1 --> P2
    subgraph P2["Phase 2: Parallel Resource & Routing Audit"]
        SA["3. Supply Agent\n(Unreserved Stock & Deficits)"]
        VA["4. Vehicle Agent\n(Capacity, Cold-Chain, Boats/Air)"]
        RA["5. Route Agent\n(Blocked Roads & Safe Bypasses)"]
    end
    P2 --> CA["6. Coordinator Agent\n(Conflict Resolution + OR-Tools CBC MILP)"]
    CA --> GATE{"Human-in-the-Loop\nApproval Gate"}
    GATE -- "Approve" --> DISP["Fleet Dispatch & Real-Time Delivery Tracking"]
    GATE -- "Reject" --> ARCH["Plan Archived (Zero Inventory/Vehicle Changes)"]
```

- **Weather Agent**: Analyses `WeatherObservation` telemetry and incoming flood alerts, flags `high`/`extreme` zones, and alerts `Route Agent` and `Coordinator Agent`.
- **Demand Agent**: Analyses `EmergencyLocation` and `EmergencyRequest` records, computes Sphere-aligned baseline needs (`water`, `food`, `medicine`, `shelter`), and flags cut-off zones requiring boat/air access.
- **Supply Agent**: Audits `Warehouse`, `WarehouseInventory`, and `SupplyItem` tables for net unreserved stock and SKU deficits.
- **Vehicle Agent**: Evaluates assignable fleet capacity (`kg`, `m3`), cold-chain/hazmat compatibility, and modal readiness.
- **Route Agent**: Evaluates `RouteSegment` corridors against weather hazards, excludes `blocked` washouts, and identifies elevated bypass routes.
- **Coordinator Agent**: Resolves cross-agent conflicts, invokes Google OR-Tools (`commit_and_dispatch=False`), records structured inter-agent messages and audit logs, and holds the plan in `awaiting_approval` until explicit human authorization (enforced with `HTTP 403` on unapproved dispatch attempts).

---

## Technology Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, Recharts, Leaflet, Lucide Icons
- **Backend**: Python, FastAPI, Uvicorn, SQLAlchemy 2.0 (Async), Pydantic v2, WebSockets
- **Database**: PostgreSQL 16 (`asyncpg`, via `docker-compose.yml` or `DATABASE_URL`) with automatic local SQLite (`aiosqlite`) fallback
- **Optimisation & Analytics**: Google OR-Tools (`CBC MILP`), scikit-learn (TF-IDF similarity), Pillow, ReportLab (PDF)
- **AI / NLP**: Built-in deterministic NLP + tactical advisor with optional configurable Google Gemini / OpenAI API integration

---

## Installation Instructions

### Prerequisites
- Python 3.11+ (verified on Python 3.14)
- Node.js 20+ and npm
- Optional: Docker & Docker Compose (for PostgreSQL 16 containerised setup)

### 1. Backend Setup
```bash
cd backend
pip install -r requirements.txt
cp .env.example .env   # Optional: configure PostgreSQL DATABASE_URL or LLM/Weather API keys
```

### 2. Frontend Setup
```bash
cd frontend
npm install
```

---

## How to Run Frontend and Backend

### Local Development
1. **Start Backend** (in terminal 1):
   ```bash
   cd backend
   uvicorn app.main:app --reload --port 8000
   ```
   *(API docs available at `http://127.0.0.1:8000/docs`. If port `8000` is occupied on your machine, start on `8001` and set `VITE_PROXY_TARGET=http://127.0.0.1:8001` for the frontend.)*

2. **Start Frontend** (in terminal 2):
   ```bash
   cd frontend
   npm run dev
   ```
   Open `http://localhost:5173` in your browser.

### Docker Compose (with PostgreSQL 16)
```bash
docker compose up --build
```

---

## Testing Instructions

### Backend Unit, Integration & Multi-Agent Acceptance Tests
```bash
cd backend
python -m pytest -v
```
Covers:
- Agent retry & timeout resilience (`test_agent_retry_and_timeout_resilience`)
- Full six-agent flood coordination pipeline, `HTTP 403` pre-approval dispatch block, approval/dispatch, simulation completion, inventory & demand consistency, and audit trail (`test_full_flood_multi_agent_acceptance_workflow`)
- Plan rejection safety workflow (`test_mission_rejection_workflow`)
- Core platform API, OR-Tools optimisation, social NLP/CV, weather shifts, personnel allocation, inventory transfers, and CSV/PDF exports (`test_api.py`)

### Frontend Type-Check & Production Build
```bash
cd frontend
npm run build
```

---

## Screenshots

> Add screenshots of your local run under `docs/screenshots/` after launching the application at `http://localhost:5173`:

- `Overview Dashboard` — Active scenario KPIs, operational Leaflet map, alert feed, and supply/weather charts.
- `Agent Command Center` — Six agent cards, inter-agent message bus, execution timeline, human approval safety gate, and post-approval delivery tracking.
- `OR-Tools Optimisation & Logistics Map` — Multi-modal allocation tables, scenario comparisons, blocked roads, and bypass corridors.

---

## Simulated-Data Limitations & External Credentials

- **Simulated Operational Data**: By default, iHELP seeds a simulated **Brahmaputra Valley Monsoon Flood 2026** scenario (`backend/app/seed.py`) with simulated weather observations, simulated citizen social media feeds (`is_simulated=True`), and simulated route-waypoint vehicle telemetry. These are explicitly labelled in the UI and database (`data_provenance`) and must not be represented as live external feeds.
- **Optional External API Credentials**:
  - **PostgreSQL**: Uses local SQLite (`ihelp.db`) unless `DATABASE_URL` is configured for PostgreSQL.
  - **LLM Providers (Gemini / OpenAI)**: Configure via `LLM_API_KEY` or the **AI Advisor → LLM API Configuration** UI drawer; falls back to the built-in local NLP & tactical decision engine when unconfigured.
  - **Weather API**: Optional `WEATHER_API_KEY` in `backend/.env`; falls back to the built-in sector weather model when unconfigured.
