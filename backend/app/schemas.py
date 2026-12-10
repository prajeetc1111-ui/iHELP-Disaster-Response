from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


# --- Scenario Schemas ---
class ScenarioLocationInput(BaseModel):
    name: str = Field(..., min_length=2, max_length=140)
    location_type: Literal["hospital", "shelter", "relief_camp", "incident_zone"] = "shelter"
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    population_affected: int = Field(default=500, ge=0)
    priority_level: int = Field(default=3, ge=1, le=5)
    accessibility_status: Literal["accessible", "restricted", "cut_off"] = "accessible"
    allowed_modes: list[Literal["road", "water", "air"]] = ["road", "water", "air"]
    notes: Optional[str] = None


class ScenarioSupplyInput(BaseModel):
    location_name: str
    item_id: int
    quantity_requested: int = Field(..., gt=0)
    urgency: Literal["critical", "high", "medium", "low"] = "high"
    deadline_hours: int = Field(default=12, ge=1, le=168)


class ScenarioWarehouseInput(BaseModel):
    name: str = Field(..., min_length=2, max_length=140)
    code: str = Field(..., min_length=2, max_length=30)
    organisation_id: int
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    capacity_tons: float = Field(default=300.0, gt=0)
    address: str = ""


class ScenarioCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=160)
    disaster_type: Literal["flood", "earthquake", "wildfire", "cyclone"]
    severity: Literal["low", "moderate", "high", "critical"] = "high"
    region_name: str = Field(..., min_length=2, max_length=140)
    center_lat: float = Field(..., ge=-90, le=90)
    center_lng: float = Field(..., ge=-180, le=180)
    radius_km: float = Field(default=30.0, gt=0, le=500)
    affected_population: int = Field(default=10000, ge=0)
    participating_org_ids: list[int] = Field(default_factory=list)
    description: Optional[str] = None
    launch_immediately: bool = False
    locations: list[ScenarioLocationInput] = Field(default_factory=list)
    supplies_needed: list[ScenarioSupplyInput] = Field(default_factory=list)
    warehouses: list[ScenarioWarehouseInput] = Field(default_factory=list)


class ScenarioUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=3, max_length=160)
    disaster_type: Optional[Literal["flood", "earthquake", "wildfire", "cyclone"]] = None
    status: Optional[Literal["draft", "active", "completed", "archived"]] = None
    severity: Optional[Literal["low", "moderate", "high", "critical"]] = None
    region_name: Optional[str] = None
    center_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    center_lng: Optional[float] = Field(default=None, ge=-180, le=180)
    radius_km: Optional[float] = Field(default=None, gt=0, le=500)
    affected_population: Optional[int] = Field(default=None, ge=0)
    participating_org_ids: Optional[list[int]] = None
    description: Optional[str] = None


# --- Emergency Location & Request Schemas ---
class EmergencyLocationCreate(ScenarioLocationInput):
    scenario_id: int


class EmergencyRequestCreate(BaseModel):
    scenario_id: int
    location_id: int
    item_id: int
    quantity_requested: int = Field(..., gt=0)
    urgency: Literal["critical", "high", "medium", "low"] = "high"
    deadline_hours: int = Field(default=12, ge=1, le=168)
    source: Literal["manual", "social_media", "field_report"] = "manual"
    notes: Optional[str] = None


class EmergencyRequestUpdate(BaseModel):
    quantity_requested: Optional[int] = Field(default=None, gt=0)
    urgency: Optional[Literal["critical", "high", "medium", "low"]] = None
    status: Optional[Literal["pending", "allocated", "in_transit", "fulfilled", "delayed", "cancelled"]] = None
    deadline_hours: Optional[int] = Field(default=None, ge=1, le=168)
    notes: Optional[str] = None


# --- Optimisation Schemas ---
class OptimizeRequest(BaseModel):
    scenario_id: int
    plan_name: str = Field(default="OR-Tools Optimal Logistics Plan", min_length=3, max_length=160)
    objective_mode: Literal["balanced", "fastest", "max_fulfilment"] = "balanced"
    avoid_weather_risk: bool = True
    respect_compatibility: bool = True
    commit_and_dispatch: bool = False


# --- Vehicle Schemas ---
class VehicleCreate(BaseModel):
    organisation_id: int
    scenario_id: Optional[int] = None
    home_warehouse_id: Optional[int] = None
    name: str = Field(..., min_length=2, max_length=120)
    callsign: str = Field(..., min_length=2, max_length=40)
    vehicle_type: Literal["truck", "boat", "helicopter", "van", "drone"]
    transport_mode: Literal["road", "water", "air"]
    capacity_kg: float = Field(..., gt=0)
    capacity_m3: float = Field(default=15.0, gt=0)
    speed_kmh: float = Field(default=45.0, gt=0)
    supports_cold_chain: bool = False
    supports_hazmat: bool = False
    current_lat: float = Field(..., ge=-90, le=90)
    current_lng: float = Field(..., ge=-180, le=180)


class VehicleUpdate(BaseModel):
    status: Optional[Literal["available", "assigned", "in_transit", "delayed", "maintenance"]] = None
    scenario_id: Optional[int] = None
    current_lat: Optional[float] = Field(default=None, ge=-90, le=90)
    current_lng: Optional[float] = Field(default=None, ge=-180, le=180)
    destination_name: Optional[str] = None


# --- Social Media Intelligence Schemas ---
class SocialReportSubmit(BaseModel):
    scenario_id: int
    platform: str = "Simulated Citizen Report"
    author_handle: str = Field(default="@citizen_reporter", min_length=2, max_length=80)
    raw_text: str = Field(..., min_length=5, max_length=2000)
    image_label: Optional[str] = None
    image_base64: Optional[str] = None


class SocialVerifyAction(BaseModel):
    verification_status: Literal["verified", "dismissed", "unverified"]
    create_emergency_request: bool = False
    location_id: Optional[int] = None
    item_id: Optional[int] = None
    quantity_requested: int = Field(default=100, gt=0)


# --- Weather Schemas ---
class WeatherSimulateShift(BaseModel):
    scenario_id: int
    zone_id: Optional[int] = None
    intensity_delta_mm: float = Field(default=25.0, ge=-50, le=120)
    wind_delta_kmh: float = Field(default=15.0, ge=-40, le=100)


# --- Personnel Schemas ---
class PersonnelCreate(BaseModel):
    organisation_id: int
    scenario_id: Optional[int] = None
    name: str = Field(..., min_length=2, max_length=120)
    role: Literal["doctor", "nurse", "firefighter", "rescue_worker", "volunteer", "driver", "logistics_officer"]
    skills: list[str] = Field(default_factory=list)
    qualification: str = Field(..., min_length=2, max_length=160)
    availability: Literal["available", "deployed", "en_route", "off_duty"] = "available"
    location_name: str = "Staging Base"
    lat: float = Field(default=26.1445, ge=-90, le=90)
    lng: float = Field(default=91.7362, ge=-180, le=180)
    transport_required: str = "none"
    phone: str = ""


class PersonnelAssign(BaseModel):
    availability: Literal["available", "deployed", "en_route", "off_duty"]
    current_assignment: Optional[str] = None
    assigned_location_id: Optional[int] = None
    assigned_service_id: Optional[int] = None


class PersonnelAutoAllocate(BaseModel):
    scenario_id: int
    service_id: Optional[int] = None


# --- Organisation, Warehouse, Inventory Schemas ---
class OrganisationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    short_code: str = Field(..., min_length=2, max_length=20)
    org_type: Literal["NGO", "Government", "UN", "Medical", "Military"]
    contact_email: str = Field(..., min_length=4, max_length=120)
    phone: str = ""
    headquarters: str = ""
    color: str = "#2563eb"
    notes: Optional[str] = None


class WarehouseCreate(BaseModel):
    scenario_id: Optional[int] = None
    organisation_id: int
    name: str = Field(..., min_length=2, max_length=140)
    code: str = Field(..., min_length=2, max_length=30)
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    capacity_tons: float = Field(default=400.0, gt=0)
    status: Literal["operational", "congested", "flood_watch", "offline"] = "operational"
    address: str = ""


class InventoryAdjust(BaseModel):
    warehouse_id: int
    item_id: int
    delta_available: int = 0
    delta_reserved: int = 0
    reorder_threshold: Optional[int] = None


class InventoryTransfer(BaseModel):
    source_warehouse_id: int
    target_warehouse_id: int
    item_id: int
    quantity: int = Field(..., gt=0)


# --- Service Operation Schemas ---
class ServiceOperationCreate(BaseModel):
    scenario_id: int
    location_id: int
    service_type: Literal[
        "search_and_rescue",
        "evacuation",
        "food_distribution",
        "medical_assistance",
        "shelter_management",
    ]
    name: str = Field(..., min_length=3, max_length=160)
    priority: int = Field(default=3, ge=1, le=5)
    target_beneficiaries: int = Field(default=500, gt=0)
    required_personnel_count: int = Field(default=4, ge=1)
    allocated_personnel_ids: list[int] = Field(default_factory=list)
    allocated_supplies: list[dict[str, Any]] = Field(default_factory=list)
    allocated_vehicle_ids: list[int] = Field(default_factory=list)
    notes: Optional[str] = None


class ServiceOperationUpdate(BaseModel):
    status: Optional[Literal["planned", "active", "completed", "paused"]] = None
    priority: Optional[int] = Field(default=None, ge=1, le=5)
    beneficiaries_served: Optional[int] = Field(default=None, ge=0)
    allocated_personnel_ids: Optional[list[int]] = None
    allocated_supplies: Optional[list[dict[str, Any]]] = None
    allocated_vehicle_ids: Optional[list[int]] = None
    notes: Optional[str] = None


# --- AI Config & Decision Support ---
class AIConfigUpdate(BaseModel):
    provider: Literal["local_nlp", "gemini", "openai"] = "local_nlp"
    model_name: str = "gemini-2.0-flash"
    api_key: Optional[str] = None
    temperature: float = Field(default=0.2, ge=0.0, le=1.0)
    auto_classify_social: bool = True
    auto_route_advisory: bool = True


class DecisionSupportQuery(BaseModel):
    scenario_id: int
    question: str = Field(default="Analyze current bottlenecks, unfulfilled demand, and weather disruptions.", max_length=1000)


# --- Multi-Agent Coordination Schemas ---
class AgentTriggerRequest(BaseModel):
    scenario_id: int
    trigger_type: Literal["flood_warning", "scenario_launch", "manual_command"] = "flood_warning"
    zone_name: Optional[str] = None
    rainfall_mm_hr: Optional[float] = Field(default=None, ge=0, le=200)
    wind_speed_kmh: Optional[float] = Field(default=None, ge=0, le=220)
    warning_message: Optional[str] = None
    timeout_seconds: float = Field(default=12.0, gt=1.0, le=60.0)


class MissionApprovalRequest(BaseModel):
    reviewed_by: str = Field(default="Ops Commander", min_length=2, max_length=120)
    review_notes: Optional[str] = None
    dispatch_immediately: bool = True


class MissionRejectionRequest(BaseModel):
    reviewed_by: str = Field(default="Ops Commander", min_length=2, max_length=120)
    review_notes: str = Field(..., min_length=3, max_length=500)
