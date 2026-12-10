from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Organisation(Base):
    __tablename__ = "organisations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    short_code: Mapped[str] = mapped_column(String(20), nullable=False)
    org_type: Mapped[str] = mapped_column(String(50), nullable=False)  # NGO, Government, UN, Medical, Military
    contact_email: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(40), nullable=False)
    headquarters: Mapped[str] = mapped_column(String(120), nullable=False)
    color: Mapped[str] = mapped_column(String(20), default="#2563eb")
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    warehouses: Mapped[list["Warehouse"]] = relationship(back_populates="organisation")
    vehicles: Mapped[list["Vehicle"]] = relationship(back_populates="organisation")
    personnel: Mapped[list["Personnel"]] = relationship(back_populates="organisation")


class DisasterScenario(Base):
    __tablename__ = "disaster_scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    disaster_type: Mapped[str] = mapped_column(String(40), nullable=False)  # flood, earthquake, wildfire, cyclone
    status: Mapped[str] = mapped_column(String(30), default="active")  # draft, active, completed, archived
    severity: Mapped[str] = mapped_column(String(30), default="critical")  # low, moderate, high, critical
    region_name: Mapped[str] = mapped_column(String(140), nullable=False)
    center_lat: Mapped[float] = mapped_column(Float, nullable=False)
    center_lng: Mapped[float] = mapped_column(Float, nullable=False)
    radius_km: Mapped[float] = mapped_column(Float, default=35.0)
    affected_area_geojson: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    affected_population: Mapped[int] = mapped_column(Integer, default=0)
    participating_org_ids: Mapped[list] = mapped_column(JSON, default=list)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    launched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    locations: Mapped[list["EmergencyLocation"]] = relationship(
        back_populates="scenario", cascade="all, delete-orphan"
    )
    requests: Mapped[list["EmergencyRequest"]] = relationship(
        back_populates="scenario", cascade="all, delete-orphan"
    )
    warehouses: Mapped[list["Warehouse"]] = relationship(back_populates="scenario")
    vehicles: Mapped[list["Vehicle"]] = relationship(back_populates="scenario")
    plans: Mapped[list["LogisticsPlan"]] = relationship(
        back_populates="scenario", cascade="all, delete-orphan"
    )


class SupplyItem(Base):
    __tablename__ = "supply_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    sku: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)  # food, water, medicine, shelter, equipment, fuel
    unit: Mapped[str] = mapped_column(String(40), nullable=False)  # kits, liters, boxes, units, tents
    weight_kg_per_unit: Mapped[float] = mapped_column(Float, default=5.0)
    volume_m3_per_unit: Mapped[float] = mapped_column(Float, default=0.02)
    is_consumable: Mapped[bool] = mapped_column(Boolean, default=True)
    is_reusable: Mapped[bool] = mapped_column(Boolean, default=False)
    compatibility_group: Mapped[str] = mapped_column(String(40), default="general")  # general, medical_cold, hazmat_fuel, food_hygiene
    requires_cold_chain: Mapped[bool] = mapped_column(Boolean, default=False)
    transport_modes_allowed: Mapped[list] = mapped_column(JSON, default=lambda: ["road", "water", "air"])
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class Warehouse(Base):
    __tablename__ = "warehouses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    scenario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    capacity_tons: Mapped[float] = mapped_column(Float, default=500.0)
    status: Mapped[str] = mapped_column(String(30), default="operational")  # operational, congested, flood_watch, offline
    address: Mapped[str] = mapped_column(String(200), default="")

    scenario: Mapped[Optional["DisasterScenario"]] = relationship(back_populates="warehouses")
    organisation: Mapped["Organisation"] = relationship(back_populates="warehouses")
    inventory_items: Mapped[list["WarehouseInventory"]] = relationship(
        back_populates="warehouse", cascade="all, delete-orphan"
    )


class WarehouseInventory(Base):
    __tablename__ = "warehouse_inventory"
    __table_args__ = (UniqueConstraint("warehouse_id", "item_id", name="uq_wh_item"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False)
    item_id: Mapped[int] = mapped_column(ForeignKey("supply_items.id"), nullable=False)
    quantity_available: Mapped[int] = mapped_column(Integer, default=0)
    quantity_reserved: Mapped[int] = mapped_column(Integer, default=0)
    quantity_in_transit: Mapped[int] = mapped_column(Integer, default=0)
    reorder_threshold: Mapped[int] = mapped_column(Integer, default=50)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    warehouse: Mapped["Warehouse"] = relationship(back_populates="inventory_items")
    item: Mapped["SupplyItem"] = relationship()


class EmergencyLocation(Base):
    __tablename__ = "emergency_locations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    location_type: Mapped[str] = mapped_column(String(40), nullable=False)  # hospital, shelter, relief_camp, incident_zone
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    population_affected: Mapped[int] = mapped_column(Integer, default=0)
    priority_level: Mapped[int] = mapped_column(Integer, default=3)  # 1 (lowest) - 5 (critical)
    accessibility_status: Mapped[str] = mapped_column(String(30), default="accessible")  # accessible, restricted, cut_off
    allowed_modes: Mapped[list] = mapped_column(JSON, default=lambda: ["road", "water", "air"])
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    scenario: Mapped["DisasterScenario"] = relationship(back_populates="locations")
    requests: Mapped[list["EmergencyRequest"]] = relationship(
        back_populates="location", cascade="all, delete-orphan"
    )


class EmergencyRequest(Base):
    __tablename__ = "emergency_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("emergency_locations.id"), nullable=False)
    item_id: Mapped[int] = mapped_column(ForeignKey("supply_items.id"), nullable=False)
    quantity_requested: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity_allocated: Mapped[int] = mapped_column(Integer, default=0)
    quantity_delivered: Mapped[int] = mapped_column(Integer, default=0)
    urgency: Mapped[str] = mapped_column(String(30), default="high")  # critical, high, medium, low
    priority_score: Mapped[float] = mapped_column(Float, default=75.0)
    status: Mapped[str] = mapped_column(String(30), default="pending")  # pending, allocated, in_transit, fulfilled, delayed, cancelled
    source: Mapped[str] = mapped_column(String(40), default="manual")  # manual, social_media, field_report
    deadline_hours: Mapped[int] = mapped_column(Integer, default=12)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    scenario: Mapped["DisasterScenario"] = relationship(back_populates="requests")
    location: Mapped["EmergencyLocation"] = relationship(back_populates="requests")
    item: Mapped["SupplyItem"] = relationship()


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id"), nullable=False)
    scenario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=True)
    home_warehouse_id: Mapped[Optional[int]] = mapped_column(ForeignKey("warehouses.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    callsign: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    vehicle_type: Mapped[str] = mapped_column(String(40), nullable=False)  # truck, boat, helicopter, van, drone
    transport_mode: Mapped[str] = mapped_column(String(20), nullable=False)  # road, water, air
    capacity_kg: Mapped[float] = mapped_column(Float, default=5000.0)
    capacity_m3: Mapped[float] = mapped_column(Float, default=20.0)
    speed_kmh: Mapped[float] = mapped_column(Float, default=45.0)
    supports_cold_chain: Mapped[bool] = mapped_column(Boolean, default=False)
    supports_hazmat: Mapped[bool] = mapped_column(Boolean, default=False)
    current_lat: Mapped[float] = mapped_column(Float, nullable=False)
    current_lng: Mapped[float] = mapped_column(Float, nullable=False)
    destination_name: Mapped[Optional[str]] = mapped_column(String(140), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="available")  # available, assigned, in_transit, delayed, maintenance
    progress_pct: Mapped[float] = mapped_column(Float, default=0.0)
    cargo_summary: Mapped[list] = mapped_column(JSON, default=list)

    organisation: Mapped["Organisation"] = relationship(back_populates="vehicles")
    scenario: Mapped[Optional["DisasterScenario"]] = relationship(back_populates="vehicles")


class RouteSegment(Base):
    __tablename__ = "route_segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    origin_warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False)
    dest_location_id: Mapped[int] = mapped_column(ForeignKey("emergency_locations.id"), nullable=False)
    mode: Mapped[str] = mapped_column(String(20), default="road")  # road, water, air
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    base_time_min: Mapped[float] = mapped_column(Float, nullable=False)
    current_time_min: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="open")  # open, flooded, blocked, congested
    risk_level: Mapped[str] = mapped_column(String(30), default="low")  # low, moderate, high, critical
    waypoints: Mapped[list] = mapped_column(JSON, default=list)  # [[lat, lng], ...]
    bypass_waypoints: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)


class LogisticsPlan(Base):
    __tablename__ = "logistics_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    objective_mode: Mapped[str] = mapped_column(String(40), default="balanced")  # balanced, fastest, max_fulfilment
    status: Mapped[str] = mapped_column(String(30), default="draft")  # draft, active, completed, archived
    total_demand_units: Mapped[int] = mapped_column(Integer, default=0)
    total_allocated_units: Mapped[int] = mapped_column(Integer, default=0)
    expected_fulfilment_rate: Mapped[float] = mapped_column(Float, default=0.0)
    avg_delivery_time_min: Mapped[float] = mapped_column(Float, default=0.0)
    total_distance_km: Mapped[float] = mapped_column(Float, default=0.0)
    unfulfilled_units: Mapped[int] = mapped_column(Integer, default=0)
    vehicles_used: Mapped[int] = mapped_column(Integer, default=0)
    solver_engine: Mapped[str] = mapped_column(String(60), default="OR-Tools MILP (CBC)")
    solver_status: Mapped[str] = mapped_column(String(40), default="OPTIMAL")
    solve_time_ms: Mapped[float] = mapped_column(Float, default=0.0)
    summary_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    scenario: Mapped["DisasterScenario"] = relationship(back_populates="plans")
    allocations: Mapped[list["DeliveryAllocation"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan"
    )


class DeliveryAllocation(Base):
    __tablename__ = "delivery_allocations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("logistics_plans.id"), nullable=False)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=False)
    request_id: Mapped[int] = mapped_column(ForeignKey("emergency_requests.id"), nullable=False)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("emergency_locations.id"), nullable=False)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), nullable=False)
    item_id: Mapped[int] = mapped_column(ForeignKey("supply_items.id"), nullable=False)
    quantity_allocated: Mapped[int] = mapped_column(Integer, nullable=False)
    route_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    route_name: Mapped[str] = mapped_column(String(160), default="")
    route_waypoints: Mapped[list] = mapped_column(JSON, default=list)
    alternative_route_waypoints: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    distance_km: Mapped[float] = mapped_column(Float, default=0.0)
    estimated_time_min: Mapped[float] = mapped_column(Float, default=0.0)
    priority_score: Mapped[float] = mapped_column(Float, default=0.0)
    expected_fulfilment_pct: Mapped[float] = mapped_column(Float, default=100.0)
    status: Mapped[str] = mapped_column(String(30), default="scheduled")  # scheduled, in_transit, delivered, delayed
    progress_pct: Mapped[float] = mapped_column(Float, default=0.0)
    weather_risk_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    weather_advisory: Mapped[Optional[str]] = mapped_column(String(240), nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    plan: Mapped["LogisticsPlan"] = relationship(back_populates="allocations")


class Personnel(Base):
    __tablename__ = "personnel"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    organisation_id: Mapped[int] = mapped_column(ForeignKey("organisations.id"), nullable=False)
    scenario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)  # doctor, nurse, firefighter, rescue_worker, volunteer, driver, logistics_officer
    skills: Mapped[list] = mapped_column(JSON, default=list)
    qualification: Mapped[str] = mapped_column(String(160), nullable=False)
    availability: Mapped[str] = mapped_column(String(30), default="available")  # available, deployed, en_route, off_duty
    current_assignment: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    assigned_location_id: Mapped[Optional[int]] = mapped_column(ForeignKey("emergency_locations.id"), nullable=True)
    assigned_service_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    location_name: Mapped[str] = mapped_column(String(140), default="Staging Base")
    lat: Mapped[float] = mapped_column(Float, default=26.1445)
    lng: Mapped[float] = mapped_column(Float, default=91.7362)
    transport_required: Mapped[str] = mapped_column(String(60), default="none")  # none, 4x4_van, rescue_boat, helicopter
    phone: Mapped[str] = mapped_column(String(40), default="")

    organisation: Mapped["Organisation"] = relationship(back_populates="personnel")


class ServiceOperation(Base):
    __tablename__ = "service_operations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("emergency_locations.id"), nullable=False)
    service_type: Mapped[str] = mapped_column(String(50), nullable=False)  # search_and_rescue, evacuation, food_distribution, medical_assistance, shelter_management
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="active")  # planned, active, completed, paused
    priority: Mapped[int] = mapped_column(Integer, default=3)  # 1-5
    target_beneficiaries: Mapped[int] = mapped_column(Integer, default=500)
    beneficiaries_served: Mapped[int] = mapped_column(Integer, default=0)
    required_personnel_count: Mapped[int] = mapped_column(Integer, default=4)
    allocated_personnel_ids: Mapped[list] = mapped_column(JSON, default=list)
    allocated_supplies: Mapped[list] = mapped_column(JSON, default=list)  # [{item_id, item_name, quantity}]
    allocated_vehicle_ids: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class SocialMediaReport(Base):
    __tablename__ = "social_media_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=False)
    platform: Mapped[str] = mapped_column(String(40), default="Simulated Social Feed")
    author_handle: Mapped[str] = mapped_column(String(80), nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    image_label: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    image_classification: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    image_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    extracted_location_name: Mapped[str] = mapped_column(String(140), default="Unknown")
    lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lng: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    incident_category: Mapped[str] = mapped_column(String(50), default="flood")  # flood, fire, injury, building_collapse, road_block, other
    detected_needs: Mapped[list] = mapped_column(JSON, default=list)  # ["food", "water", "medicine", "rescue"]
    urgency_score: Mapped[float] = mapped_column(Float, default=0.7)
    credibility_score: Mapped[float] = mapped_column(Float, default=0.65)
    duplicate_of_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="unverified")  # unverified, verified, dismissed
    linked_request_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WeatherObservation(Base):
    __tablename__ = "weather_observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=False)
    zone_name: Mapped[str] = mapped_column(String(140), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    condition: Mapped[str] = mapped_column(String(80), nullable=False)
    temperature_c: Mapped[float] = mapped_column(Float, default=27.0)
    rainfall_mm_hr: Mapped[float] = mapped_column(Float, default=0.0)
    wind_speed_kmh: Mapped[float] = mapped_column(Float, default=15.0)
    visibility_km: Mapped[float] = mapped_column(Float, default=6.0)
    flood_risk: Mapped[str] = mapped_column(String(30), default="moderate")  # low, moderate, high, extreme
    disruption_alert: Mapped[Optional[str]] = mapped_column(String(240), nullable=True)
    forecast_6h: Mapped[list] = mapped_column(JSON, default=list)  # [{hour, rainfall_mm_hr, wind_kmh, risk}]
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AlertLog(Base):
    __tablename__ = "alert_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    scenario_id: Mapped[Optional[int]] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=True)
    severity: Mapped[str] = mapped_column(String(30), default="warning")  # critical, warning, info
    category: Mapped[str] = mapped_column(String(50), default="logistics")
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AIConfig(Base):
    __tablename__ = "ai_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    provider: Mapped[str] = mapped_column(String(40), default="local_nlp")  # local_nlp, gemini, openai
    model_name: Mapped[str] = mapped_column(String(80), default="gemini-2.0-flash")
    api_key: Mapped[str] = mapped_column(String(256), default="")
    temperature: Mapped[float] = mapped_column(Float, default=0.2)
    auto_classify_social: Mapped[bool] = mapped_column(Boolean, default=True)
    auto_route_advisory: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AgentMissionRun(Base):
    __tablename__ = "agent_mission_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(50), default="flood_warning")  # flood_warning, scenario_launch, manual_command
    trigger_summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="running")  # running, awaiting_approval, approved_dispatched, rejected, completed, failed
    logistics_plan_id: Mapped[Optional[int]] = mapped_column(ForeignKey("logistics_plans.id"), nullable=True)
    human_decision: Mapped[str] = mapped_column(String(30), default="pending")  # pending, approved, rejected
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    review_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    total_execution_ms: Mapped[float] = mapped_column(Float, default=0.0)
    coordination_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    proposed_plan_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    agent_messages: Mapped[list] = mapped_column(JSON, default=list)
    data_provenance: Mapped[str] = mapped_column(String(80), default="Simulated Operational Database")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    steps: Mapped[list["AgentExecutionStep"]] = relationship(
        back_populates="mission", cascade="all, delete-orphan"
    )
    audit_logs: Mapped[list["AgentAuditLog"]] = relationship(
        back_populates="mission", cascade="all, delete-orphan"
    )


class AgentExecutionStep(Base):
    __tablename__ = "agent_execution_steps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    mission_id: Mapped[int] = mapped_column(ForeignKey("agent_mission_runs.id"), nullable=False)
    agent_name: Mapped[str] = mapped_column(String(60), nullable=False)
    agent_role: Mapped[str] = mapped_column(String(120), nullable=False)
    step_order: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="pending")  # pending, running, completed, retried, failed, timed_out
    execution_time_ms: Mapped[float] = mapped_column(Float, default=0.0)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    findings: Mapped[list] = mapped_column(JSON, default=list)
    decisions: Mapped[list] = mapped_column(JSON, default=list)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    output_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    mission: Mapped["AgentMissionRun"] = relationship(back_populates="steps")


class AgentAuditLog(Base):
    __tablename__ = "agent_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    mission_id: Mapped[int] = mapped_column(ForeignKey("agent_mission_runs.id"), nullable=False)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("disaster_scenarios.id"), nullable=False)
    actor: Mapped[str] = mapped_column(String(80), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    decision_detail: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    mission: Mapped["AgentMissionRun"] = relationship(back_populates="audit_logs")
