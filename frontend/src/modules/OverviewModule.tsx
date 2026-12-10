import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Boxes,
  CheckCircle2,
  Clock,
  CloudRain,
  Flame,
  PackageCheck,
  Truck,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import type { DashboardOverview, ModuleId } from "../types";
import { LeafletMap } from "../components/LeafletMap";
import { SeverityBadge } from "../components/SeverityBadge";

interface Props {
  scenarioId: number;
  refreshToken: number;
  onNavigate: (mod: ModuleId) => void;
  onDataChanged: () => void;
}

export const OverviewModule: React.FC<Props> = ({
  scenarioId,
  refreshToken,
  onNavigate,
  onDataChanged,
}) => {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    api
      .get<DashboardOverview>(`/api/dashboard/overview?scenario_id=${scenarioId}`)
      .then((res) => {
        setData(res);
        setError("");
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [scenarioId, refreshToken]);

  const acknowledgeAlert = async (id: number) => {
    await api.post(`/api/alerts/${id}/acknowledge`);
    onDataChanged();
  };

  if (loading && !data) {
    return <div className="p-8 text-center text-slate-500">Loading command center telemetry...</div>;
  }
  if (error || !data) {
    return (
      <div className="p-6 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm">
        Failed to load dashboard overview: {error}
      </div>
    );
  }

  const { kpis, active_scenario, charts, map_summary, alerts } = data;

  const kpiCards = [
    { label: "Active Scenarios", value: kpis.active_scenarios, icon: Flame, tone: "text-blue-600 bg-blue-50", mod: "scenarios" as ModuleId },
    { label: "Affected Population", value: kpis.total_affected_population.toLocaleString(), icon: Users, tone: "text-rose-600 bg-rose-50", mod: "scenarios" as ModuleId },
    { label: "Pending Requests", value: kpis.pending_emergency_requests, icon: AlertTriangle, tone: "text-amber-600 bg-amber-50", mod: "optimisation" as ModuleId },
    { label: "Available Supplies", value: kpis.available_supplies.toLocaleString(), icon: Boxes, tone: "text-emerald-600 bg-emerald-50", mod: "inventory" as ModuleId },
    { label: "Active Vehicles", value: `${kpis.active_transport_vehicles} / ${kpis.total_vehicles}`, icon: Truck, tone: "text-sky-600 bg-sky-50", mod: "logistics_map" as ModuleId },
    { label: "Personnel Available", value: `${kpis.personnel_available} / ${kpis.total_personnel}`, icon: Activity, tone: "text-indigo-600 bg-indigo-50", mod: "personnel" as ModuleId },
    { label: "Deliveries Completed", value: kpis.deliveries_completed, icon: PackageCheck, tone: "text-emerald-700 bg-emerald-50", mod: "reports" as ModuleId },
    { label: "Delayed Deliveries", value: kpis.delayed_deliveries, icon: Clock, tone: "text-amber-700 bg-amber-50", mod: "logistics_map" as ModuleId },
    { label: "Critical Alerts", value: kpis.critical_alerts, icon: AlertTriangle, tone: "text-red-700 bg-red-50", mod: "overview" as ModuleId },
    { label: "Weather Disruptions", value: kpis.weather_disruptions, icon: CloudRain, tone: "text-cyan-700 bg-cyan-50", mod: "weather" as ModuleId },
  ];

  return (
    <div className="space-y-6">
      {/* Active Scenario Header Banner */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <SeverityBadge value={active_scenario.severity} />
            <SeverityBadge value={active_scenario.status} />
            <span className="text-xs font-medium text-slate-500 uppercase tracking-wider">
              {active_scenario.disaster_type} • {active_scenario.region_name}
            </span>
          </div>
          <h2 className="text-xl font-bold text-slate-900 mt-1.5">{active_scenario.name}</h2>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <button
            onClick={() => onNavigate("optimisation")}
            className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium shadow-xs"
          >
            Run OR-Tools Optimizer
          </button>
          <button
            onClick={() => onNavigate("logistics_map")}
            className="px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-sm font-medium"
          >
            Open Live Tactical Map
          </button>
        </div>
      </div>

      {/* 10 Operational KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3.5">
        {kpiCards.map((c) => {
          const Icon = c.icon;
          return (
            <button
              key={c.label}
              onClick={() => onNavigate(c.mod)}
              className="text-left bg-white rounded-xl border border-slate-200 p-4 hover:border-blue-300 hover:shadow-sm transition-all"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-medium text-slate-500">{c.label}</span>
                <span className={`p-1.5 rounded-lg ${c.tone}`}>
                  <Icon className="w-4 h-4" />
                </span>
              </div>
              <div className="text-2xl font-bold text-slate-900 tracking-tight">{c.value}</div>
            </button>
          );
        })}
      </div>

      {/* Map + Alerts Row */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
        <div className="xl:col-span-2 bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Operational Theater Overview</h3>
              <p className="text-xs text-slate-500">
                Warehouses (WH), Hospitals (H), Shelters (S), Relief Camps (C) &amp; Live Fleet
              </p>
            </div>
            <button
              onClick={() => onNavigate("logistics_map")}
              className="text-xs font-semibold text-blue-600 hover:text-blue-700"
            >
              Expand Full Map &rarr;
            </button>
          </div>
          <LeafletMap
            center={[active_scenario.center_lat, active_scenario.center_lng]}
            zoom={9}
            heightClass="h-[360px]"
            disasterRadiusKm={active_scenario.radius_km}
            disasterType={active_scenario.disaster_type}
            warehouses={map_summary.warehouses}
            locations={map_summary.locations}
            vehicles={map_summary.vehicles}
          />
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-slate-900">Command Alert Feed</h3>
            <span className="text-xs text-slate-500">{alerts.filter((a) => !a.acknowledged).length} unread</span>
          </div>
          <div className="flex-1 overflow-y-auto space-y-2.5 max-h-[360px] pr-1">
            {alerts.map((al) => (
              <div
                key={al.id}
                className={`p-3 rounded-lg border text-xs ${
                  al.acknowledged
                    ? "bg-slate-50 border-slate-200 opacity-70"
                    : al.severity === "critical"
                      ? "bg-red-50/70 border-red-200"
                      : "bg-amber-50/60 border-amber-200"
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <SeverityBadge value={al.severity} />
                  {!al.acknowledged && (
                    <button
                      onClick={() => acknowledgeAlert(al.id)}
                      className="text-[11px] font-medium text-slate-600 hover:text-slate-900 flex items-center gap-1"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" /> Ack
                    </button>
                  )}
                </div>
                <div className="font-semibold text-slate-900">{al.title}</div>
                <p className="text-slate-600 mt-0.5 leading-relaxed">{al.message}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-1">Supply Demand vs Allocation &amp; Delivery</h3>
          <p className="text-xs text-slate-500 mb-3">Units requested vs OR-Tools allocated vs delivered by category</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.supply_vs_demand}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="category" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="requested" name="Requested" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="allocated" name="Allocated" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                <Bar dataKey="delivered" name="Delivered" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <h3 className="text-sm font-semibold text-slate-900 mb-1">Sector Weather &amp; Fleet Mode Status</h3>
          <p className="text-xs text-slate-500 mb-3">Rainfall intensity (mm/hr) &amp; wind speed (km/h) across active zones</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.weather_severity}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="zone" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="rainfall" name="Rainfall (mm/hr)" fill="#0284c7" radius={[4, 4, 0, 0]} />
                <Bar dataKey="wind" name="Wind (km/h)" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};
