export type ModuleId =
  | "overview"
  | "agent_center"
  | "scenarios"
  | "optimisation"
  | "logistics_map"
  | "social_media"
  | "weather"
  | "personnel"
  | "inventory"
  | "services"
  | "reports";

export interface ScenarioLocation {
  id: number;
  scenario_id?: number;
  name: string;
  location_type: "hospital" | "shelter" | "relief_camp" | "incident_zone";
  lat: number;
  lng: number;
  population_affected: number;
  priority_level: number;
  accessibility_status: "accessible" | "restricted" | "cut_off";
  allowed_modes: ("road" | "water" | "air")[];
  notes?: string;
}

export interface DisasterScenario {
  id: number;
  name: string;
  disaster_type: "flood" | "earthquake" | "wildfire" | "cyclone";
  status: "draft" | "active" | "completed" | "archived";
  severity: "low" | "moderate" | "high" | "critical";
  region_name: string;
  center_lat: number;
  center_lng: number;
  radius_km: number;
  affected_population: number;
  participating_org_ids: number[];
  description?: string;
  created_at?: string;
  launched_at?: string;
  location_count?: number;
  request_count?: number;
  warehouse_count?: number;
  locations?: ScenarioLocation[];
}

export interface AlertItem {
  id: number;
  severity: "critical" | "warning" | "info";
  category: string;
  title: string;
  message: string;
  acknowledged: boolean;
  created_at: string;
}

export interface DashboardOverview {
  active_scenario: DisasterScenario;
  kpis: {
    active_scenarios: number;
    total_affected_population: number;
    pending_emergency_requests: number;
    available_supplies: number;
    active_transport_vehicles: number;
    total_vehicles: number;
    personnel_available: number;
    total_personnel: number;
    deliveries_completed: number;
    deliveries_in_transit: number;
    delayed_deliveries: number;
    critical_alerts: number;
    weather_disruptions: number;
  };
  charts: {
    supply_vs_demand: { category: string; requested: number; allocated: number; delivered: number }[];
    fleet_by_mode: { mode: string; total: number; active: number; available: number }[];
    weather_severity: { zone: string; rainfall: number; wind: number; risk: string }[];
  };
  map_summary: {
    warehouses: { id: number; name: string; code: string; lat: number; lng: number; status: string }[];
    locations: ScenarioLocation[];
    vehicles: {
      id: number;
      name: string;
      callsign: string;
      vehicle_type: string;
      transport_mode: "road" | "water" | "air";
      lat: number;
      lng: number;
      status: string;
      destination_name?: string;
      progress_pct: number;
    }[];
  };
  alerts: AlertItem[];
}

export interface EmergencyRequestItem {
  id: number;
  scenario_id: number;
  location_id: number;
  location_name: string;
  accessibility_status: string;
  item_id: number;
  item_name: string;
  item_category: string;
  unit: string;
  quantity_requested: number;
  quantity_allocated: number;
  quantity_delivered: number;
  urgency: "critical" | "high" | "medium" | "low";
  priority_score: number;
  status: string;
  source: string;
  deadline_hours: number;
  notes?: string;
}

export interface DeliveryAllocation {
  id: number;
  plan_id?: number;
  request_id?: number;
  warehouse_id: number;
  warehouse_name: string;
  location_id: number;
  location_name: string;
  vehicle_id: number;
  vehicle_callsign: string;
  vehicle_name?: string;
  item_id: number;
  item_name: string;
  unit?: string;
  quantity_allocated: number;
  route_mode: "road" | "water" | "air";
  route_name: string;
  route_waypoints: [number, number][];
  alternative_route_waypoints?: [number, number][] | null;
  distance_km: number;
  estimated_time_min: number;
  priority_score: number;
  expected_fulfilment_pct?: number;
  status: string;
  progress_pct: number;
  weather_risk_flag: boolean;
  weather_advisory?: string | null;
}

export interface LogisticsPlan {
  id: number;
  scenario_id: number;
  name: string;
  objective_mode: string;
  status: string;
  total_demand_units: number;
  total_allocated_units: number;
  unfulfilled_units: number;
  expected_fulfilment_rate: number;
  avg_delivery_time_min: number;
  total_distance_km: number;
  vehicles_used: number;
  solver_engine: string;
  solver_status: string;
  solve_time_ms: number;
  summary_notes?: string;
  created_at?: string;
  allocations: DeliveryAllocation[];
}

export interface VehicleItem {
  id: number;
  organisation_id: number;
  organisation_code: string;
  scenario_id?: number;
  name: string;
  callsign: string;
  vehicle_type: string;
  transport_mode: "road" | "water" | "air";
  capacity_kg: number;
  capacity_m3: number;
  speed_kmh: number;
  supports_cold_chain: boolean;
  supports_hazmat: boolean;
  current_lat: number;
  current_lng: number;
  destination_name?: string | null;
  status: string;
  progress_pct: number;
  cargo_summary: { item_name: string; quantity: number; unit: string }[];
}

export interface RouteSegmentItem {
  id: number;
  scenario_id: number;
  name: string;
  origin_warehouse_id: number;
  dest_location_id: number;
  mode: string;
  distance_km: number;
  base_time_min: number;
  current_time_min: number;
  status: "open" | "flooded" | "blocked" | "congested";
  risk_level: string;
  waypoints: [number, number][];
  bypass_waypoints?: [number, number][] | null;
}

export interface SocialReport {
  id: number;
  scenario_id: number;
  platform: string;
  author_handle: string;
  raw_text: string;
  image_label?: string | null;
  image_classification?: string | null;
  image_confidence?: number | null;
  extracted_location_name: string;
  lat?: number | null;
  lng?: number | null;
  incident_category: string;
  detected_needs: string[];
  urgency_score: number;
  credibility_score: number;
  duplicate_of_id?: number | null;
  verification_status: "verified" | "unverified" | "dismissed";
  linked_request_id?: number | null;
  is_simulated: boolean;
  created_at?: string;
}

export interface WeatherZone {
  id: number;
  scenario_id: number;
  zone_name: string;
  lat: number;
  lng: number;
  condition: string;
  temperature_c: number;
  rainfall_mm_hr: number;
  wind_speed_kmh: number;
  visibility_km: number;
  flood_risk: "low" | "moderate" | "high" | "extreme";
  disruption_alert?: string | null;
  forecast_6h: { hour: string; rainfall_mm_hr: number; wind_kmh: number; risk: string }[];
}

export interface PersonnelItem {
  id: number;
  organisation_id: number;
  organisation_code: string;
  name: string;
  role: string;
  skills: string[];
  qualification: string;
  availability: "available" | "deployed" | "en_route" | "off_duty";
  current_assignment?: string | null;
  assigned_location_id?: number | null;
  assigned_service_id?: number | null;
  location_name: string;
  lat: number;
  lng: number;
  transport_required: string;
  phone: string;
}

export interface OrganisationItem {
  id: number;
  name: string;
  short_code: string;
  org_type: string;
  contact_email: string;
  phone: string;
  headquarters: string;
  color: string;
  notes?: string;
  warehouse_count: number;
}

export interface SupplyItemMeta {
  id: number;
  sku: string;
  name: string;
  category: string;
  unit: string;
  weight_kg_per_unit: number;
  volume_m3_per_unit: number;
  is_consumable: boolean;
  is_reusable: boolean;
  compatibility_group: string;
  requires_cold_chain: boolean;
  transport_modes_allowed: string[];
  description?: string;
}

export interface WarehouseItem {
  id: number;
  scenario_id?: number;
  organisation_id: number;
  organisation_name: string;
  organisation_code: string;
  name: string;
  code: string;
  lat: number;
  lng: number;
  capacity_tons: number;
  status: string;
  address: string;
  total_units_available: number;
  total_units_reserved: number;
  inventory: {
    id: number;
    item_id: number;
    sku: string;
    item_name: string;
    category: string;
    unit: string;
    is_consumable: boolean;
    is_reusable: boolean;
    quantity_available: number;
    quantity_reserved: number;
    quantity_in_transit: number;
    reorder_threshold: number;
    low_stock: boolean;
  }[];
}

export interface ServiceOpItem {
  id: number;
  scenario_id: number;
  location_id: number;
  location_name: string;
  service_type: string;
  name: string;
  status: string;
  priority: number;
  target_beneficiaries: number;
  beneficiaries_served: number;
  required_personnel_count: number;
  allocated_personnel_ids: number[];
  allocated_personnel: { id: number; name: string; role: string }[];
  allocated_supplies: { item_id: number; item_name: string; quantity: number }[];
  allocated_vehicle_ids: number[];
  allocated_vehicles: { id: number; callsign: string; type: string }[];
  notes?: string;
}

export interface AIConfigData {
  provider: "local_nlp" | "gemini" | "openai";
  model_name: string;
  has_api_key: boolean;
  api_key_masked: string;
  temperature: number;
  auto_classify_social: boolean;
  auto_route_advisory: boolean;
}

export interface AgentStepItem {
  id: number;
  agent_name: string;
  agent_role: string;
  step_order: number;
  status: "pending" | "running" | "completed" | "retried" | "failed" | "timed_out";
  execution_time_ms: number;
  retry_count: number;
  findings: string[];
  decisions: string[];
  warnings: string[];
  output_payload: Record<string, unknown>;
  error_message?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface AgentMessageItem {
  sender: string;
  recipient: string;
  message_type: string;
  summary: string;
  payload: Record<string, unknown>;
  timestamp: string;
}

export interface AgentAuditLogItem {
  id: number;
  actor: string;
  action: string;
  decision_detail: string;
  metadata: Record<string, unknown>;
  created_at?: string | null;
}

export interface AgentMissionRun {
  id: number;
  scenario_id: number;
  trigger_type: string;
  trigger_summary: string;
  status: "running" | "awaiting_approval" | "approved_dispatched" | "rejected" | "completed" | "failed";
  logistics_plan_id?: number | null;
  human_decision: "pending" | "approved" | "rejected";
  reviewed_by?: string | null;
  review_notes?: string | null;
  reviewed_at?: string | null;
  total_execution_ms: number;
  coordination_summary?: string | null;
  proposed_plan: {
    plan_id?: number;
    plan_name?: string;
    objective_mode?: string;
    solver_status?: string;
    solve_time_ms?: number;
    expected_fulfilment_rate?: number;
    total_allocated_units?: number;
    total_demand_units?: number;
    vehicles_used?: number;
    affected_zones?: { zone_name: string; flood_risk: string; rainfall_mm_hr: number; wind_speed_kmh: number }[];
    affected_locations?: {
      id: number;
      name: string;
      location_type: string;
      population_affected: number;
      accessibility_status: string;
      priority_level: number;
    }[];
    selected_vehicles?: {
      id: number;
      callsign: string;
      vehicle_type: string;
      transport_mode: string;
      capacity_kg: number;
    }[];
    proposed_routes?: {
      route_name: string;
      mode: string;
      distance_km: number;
      eta_min: number;
      weather_risk: boolean;
    }[];
    allocations?: {
      allocation_id: number;
      warehouse: string;
      destination: string;
      item: string;
      unit: string;
      quantity: number;
      vehicle: string;
      mode: string;
      route: string;
      eta_min: number;
      priority_score: number;
      weather_risk: boolean;
    }[];
  };
  agent_messages: AgentMessageItem[];
  data_provenance: string;
  created_at?: string | null;
  steps: AgentStepItem[];
  live_deliveries: {
    id: number;
    warehouse: string;
    destination: string;
    item: string;
    vehicle: string;
    mode: string;
    quantity: number;
    status: string;
    progress_pct: number;
    eta_min: number;
  }[];
  audit_logs: AgentAuditLogItem[];
}
