import React, { useEffect, useState } from "react";
import { Download, FileSpreadsheet, FileText } from "lucide-react";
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
import { SeverityBadge } from "../components/SeverityBadge";

interface ReportSummary {
  scenario: {
    id: number;
    name: string;
    disaster_type: string;
    severity: string;
    region_name: string;
    affected_population: number;
  };
  kpis: {
    total_requested_units: number;
    total_allocated_units: number;
    total_delivered_units: number;
    unfulfilled_units: number;
    fulfilment_rate_pct: number;
    deliveries_total: number;
    deliveries_completed: number;
    deliveries_in_transit: number;
    deliveries_delayed: number;
    vehicle_utilisation_pct: number;
    personnel_utilisation_pct: number;
  };
  category_breakdown: { category: string; requested: number; allocated: number; delivered: number }[];
  warehouse_stock: { warehouse: string; code: string; available: number; reserved: number }[];
  scenario_plans: {
    id: number;
    name: string;
    objective_mode: string;
    status: string;
    expected_fulfilment_rate: number;
    avg_delivery_time_min: number;
    total_distance_km: number;
    vehicles_used: number;
    solve_time_ms: number;
  }[];
  deliveries: {
    id: number;
    warehouse: string;
    location: string;
    item: string;
    vehicle: string;
    mode: string;
    quantity: number;
    eta_min: number;
    status: string;
    progress_pct: number;
  }[];
}

interface Props {
  scenarioId: number;
  refreshToken: number;
}

export const ReportsModule: React.FC<Props> = ({ scenarioId, refreshToken }) => {
  const [report, setReport] = useState<ReportSummary | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setError("");
    api
      .get<ReportSummary>(`/api/reports/summary?scenario_id=${scenarioId}`)
      .then(setReport)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Failed to load report"));
  }, [scenarioId, refreshToken]);

  if (error) {
    return (
      <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700">
        {error}
      </div>
    );
  }
  if (!report) return <div className="p-8 text-center text-slate-500">Generating operational analytics...</div>;

  const { kpis, scenario } = report;

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Simulation Performance &amp; Operational Reporting</h2>
          <p className="text-xs text-slate-500">
            {scenario.name} • {scenario.region_name} • Affected: {scenario.affected_population.toLocaleString()}
          </p>
        </div>
        <div className="flex gap-2">
          <a
            href={api.exportUrl(`/api/reports/export/csv?scenario_id=${scenarioId}`)}
            download
            className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold flex items-center gap-1.5"
          >
            <FileSpreadsheet className="w-4 h-4 text-emerald-600" /> Export CSV
          </a>
          <a
            href={api.exportUrl(`/api/reports/export/pdf?scenario_id=${scenarioId}`)}
            download
            className="px-3.5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold flex items-center gap-1.5"
          >
            <FileText className="w-4 h-4 text-sky-400" /> <Download className="w-3.5 h-3.5" /> Export PDF Report
          </a>
        </div>
      </div>

      {/* Key Simulation KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3.5">
        {[
          { label: "Fulfilment Rate", value: `${kpis.fulfilment_rate_pct}%`, sub: `${kpis.total_delivered_units}/${kpis.total_requested_units} units` },
          { label: "Unfulfilled Demand", value: kpis.unfulfilled_units.toLocaleString(), sub: "Remaining units" },
          { label: "Completed Deliveries", value: kpis.deliveries_completed, sub: `of ${kpis.deliveries_total} dispatched` },
          { label: "Delayed Deliveries", value: kpis.deliveries_delayed, sub: `${kpis.deliveries_in_transit} in transit` },
          { label: "Vehicle Utilisation", value: `${kpis.vehicle_utilisation_pct}%`, sub: "Fleet deployed" },
          { label: "Personnel Utilisation", value: `${kpis.personnel_utilisation_pct}%`, sub: "Responders deployed" },
        ].map((m) => (
          <div key={m.label} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <div className="text-xs text-slate-500">{m.label}</div>
            <div className="text-xl font-bold text-slate-900 mt-1">{m.value}</div>
            <div className="text-[11px] text-slate-400 mt-0.5">{m.sub}</div>
          </div>
        ))}
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <h3 className="text-sm font-bold text-slate-900 mb-3">Demand Fulfilment by Supply Category</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={report.category_breakdown}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="category" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="requested" name="Requested" fill="#cbd5e1" radius={[4, 4, 0, 0]} />
                <Bar dataKey="allocated" name="Allocated" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                <Bar dataKey="delivered" name="Delivered" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <h3 className="text-sm font-bold text-slate-900 mb-3">Warehouse Inventory Available vs Reserved</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={report.warehouse_stock}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="code" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="available" name="Available Units" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                <Bar dataKey="reserved" name="Reserved Units" fill="#f59e0b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Scenario Plans Comparison Table */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
        <h3 className="text-sm font-bold text-slate-900 mb-3">Optimisation Scenario Comparison Matrix</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="py-2 px-3">Plan Name</th>
                <th className="py-2 px-3">Objective</th>
                <th className="py-2 px-3">Status</th>
                <th className="py-2 px-3">Expected Fulfilment</th>
                <th className="py-2 px-3">Avg Delivery Time</th>
                <th className="py-2 px-3">Total Distance</th>
                <th className="py-2 px-3">Vehicles Used</th>
                <th className="py-2 px-3">Solver Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {report.scenario_plans.map((p) => (
                <tr key={p.id}>
                  <td className="py-2 px-3 font-semibold text-slate-900">{p.name}</td>
                  <td className="py-2 px-3 capitalize">{p.objective_mode.replace("_", " ")}</td>
                  <td className="py-2 px-3"><SeverityBadge value={p.status} /></td>
                  <td className="py-2 px-3 font-bold text-emerald-700">{p.expected_fulfilment_rate}%</td>
                  <td className="py-2 px-3">{p.avg_delivery_time_min} min</td>
                  <td className="py-2 px-3">{p.total_distance_km} km</td>
                  <td className="py-2 px-3">{p.vehicles_used}</td>
                  <td className="py-2 px-3 font-mono">{p.solve_time_ms} ms</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
