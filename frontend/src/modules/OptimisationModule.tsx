import React, { useEffect, useState } from "react";
import { Cpu, GitCompare, Plus, Send, ShieldAlert, Zap } from "lucide-react";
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
import type {
  EmergencyRequestItem,
  LogisticsPlan,
  ScenarioLocation,
  SupplyItemMeta,
} from "../types";
import { SeverityBadge } from "../components/SeverityBadge";

interface Props {
  scenarioId: number;
  refreshToken: number;
  onDataChanged: () => void;
}

export const OptimisationModule: React.FC<Props> = ({
  scenarioId,
  refreshToken,
  onDataChanged,
}) => {
  const [plans, setPlans] = useState<LogisticsPlan[]>([]);
  const [requests, setRequests] = useState<EmergencyRequestItem[]>([]);
  const [locations, setLocations] = useState<ScenarioLocation[]>([]);
  const [items, setItems] = useState<SupplyItemMeta[]>([]);
  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(null);

  // Optimizer parameters
  const [planName, setPlanName] = useState("OR-Tools Multi-Modal Wave Plan");
  const [objectiveMode, setObjectiveMode] = useState<"balanced" | "fastest" | "max_fulfilment">("balanced");
  const [avoidWeather, setAvoidWeather] = useState(true);
  const [respectCompat, setRespectCompat] = useState(true);
  const [optimizing, setOptimizing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Add Emergency Request Modal/Inline
  const [showAddReq, setShowAddReq] = useState(false);
  const [reqLocId, setReqLocId] = useState<number>(0);
  const [reqItemId, setReqItemId] = useState<number>(0);
  const [reqQty, setReqQty] = useState(120);
  const [reqUrgency, setReqUrgency] = useState<"critical" | "high" | "medium" | "low">("critical");
  const [reqDeadline, setReqDeadline] = useState(6);

  const loadData = async () => {
    const [p, r, l, it] = await Promise.all([
      api.get<LogisticsPlan[]>(`/api/logistics/plans?scenario_id=${scenarioId}`),
      api.get<EmergencyRequestItem[]>(`/api/requests?scenario_id=${scenarioId}`),
      api.get<ScenarioLocation[]>(`/api/locations?scenario_id=${scenarioId}`),
      api.get<SupplyItemMeta[]>("/api/items"),
    ]);
    setPlans(p);
    setRequests(r);
    setLocations(l);
    setItems(it);
    if (p.length > 0 && (!selectedPlanId || !p.some((x) => x.id === selectedPlanId))) {
      setSelectedPlanId(p[0].id);
    } else if (p.length === 0) {
      setSelectedPlanId(null);
    }
    if (l.length > 0 && !l.some((x) => x.id === reqLocId)) {
      setReqLocId(l[0].id);
    } else if (l.length === 0) {
      setReqLocId(0);
    }
    if (it.length > 0 && reqItemId === 0) setReqItemId(it[0].id);
  };

  useEffect(() => {
    loadData().catch(() => {});
  }, [scenarioId, refreshToken]);

  const runOptimizer = async (commitNow: boolean) => {
    setOptimizing(true);
    setError("");
    setNotice("");
    try {
      const res = await api.post<{
        plan_id: number;
        solver_status: string;
        solve_time_ms: number;
        expected_fulfilment_rate: number;
        total_allocated_units: number;
        vehicles_used: number;
      }>("/api/logistics/optimize", {
        scenario_id: scenarioId,
        plan_name: `${planName} (${objectiveMode})`,
        objective_mode: objectiveMode,
        avoid_weather_risk: avoidWeather,
        respect_compatibility: respectCompat,
        commit_and_dispatch: commitNow,
      });
      setNotice(
        `OR-Tools ${res.solver_status} in ${res.solve_time_ms} ms — Allocated ${res.total_allocated_units} units (${res.expected_fulfilment_rate}% fulfilment) across ${res.vehicles_used} vehicles.`
      );
      setSelectedPlanId(res.plan_id);
      await loadData();
      onDataChanged();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Optimization failed");
    } finally {
      setOptimizing(false);
    }
  };

  const dispatchPlan = async (planId: number) => {
    setError("");
    try {
      await api.post(`/api/logistics/plans/${planId}/dispatch`);
      setNotice(`Logistics Plan #${planId} dispatched to live fleet & reserved warehouse inventory.`);
      await loadData();
      onDataChanged();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Dispatch failed");
    }
  };

  const addEmergencyRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (!reqLocId || !reqItemId) {
      setError("Please create at least one Emergency Location in Disaster Scenarios before adding a request.");
      return;
    }
    try {
      await api.post("/api/requests", {
        scenario_id: scenarioId,
        location_id: reqLocId,
        item_id: reqItemId,
        quantity_requested: reqQty,
        urgency: reqUrgency,
        deadline_hours: reqDeadline,
        source: "manual",
      });
      setShowAddReq(false);
      setNotice("Emergency request added and demand priority recalculated.");
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to submit emergency request");
    }
  };

  const activePlan = plans.find((p) => p.id === selectedPlanId) || plans[0];

  const comparisonData = plans.slice(0, 5).map((p) => ({
    name: p.name.slice(0, 20),
    fulfilment: p.expected_fulfilment_rate,
    avgEta: p.avg_delivery_time_min,
  }));

  return (
    <div className="space-y-6">
      {/* Header & OR-Tools Control Panel */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Cpu className="w-5 h-5 text-blue-600" />
              <h2 className="text-lg font-bold text-slate-900">
                OR-Tools Logistics Optimisation &amp; Simulation Engine
              </h2>
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              Mixed-Integer Linear Programming (CBC) solver for multi-commodity, multi-modal, capacity, compatibility &amp; disruption-aware allocation.
            </p>
          </div>
          <button
            onClick={() => setShowAddReq((v) => !v)}
            className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 flex items-center gap-1.5 self-start"
          >
            <Plus className="w-4 h-4" /> Add Emergency Request
          </button>
        </div>

        {showAddReq && (
          <form onSubmit={addEmergencyRequest} className="p-4 rounded-xl bg-slate-50 border border-slate-200 grid grid-cols-1 sm:grid-cols-6 gap-3 items-end">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Emergency Location</label>
              <select
                value={reqLocId}
                onChange={(e) => setReqLocId(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs bg-white"
              >
                {locations.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name} ({l.accessibility_status})
                  </option>
                ))}
              </select>
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Required Supply Item</label>
              <select
                value={reqItemId}
                onChange={(e) => setReqItemId(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs bg-white"
              >
                {items.map((it) => (
                  <option key={it.id} value={it.id}>
                    {it.name} ({it.unit})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Qty</label>
              <input
                type="number"
                min={1}
                value={reqQty}
                onChange={(e) => setReqQty(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs bg-white"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Urgency</label>
              <select
                value={reqUrgency}
                onChange={(e) => setReqUrgency(e.target.value as typeof reqUrgency)}
                className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs bg-white"
              >
                <option value="critical">Critical</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
            <div className="sm:col-span-6 flex justify-end gap-2">
              <button type="button" onClick={() => setShowAddReq(false)} className="px-3 py-1.5 text-xs text-slate-600">
                Cancel
              </button>
              <button type="submit" className="px-4 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-semibold">
                Submit Request &amp; Recalculate Demand
              </button>
            </div>
          </form>
        )}

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 pt-2 border-t border-slate-100">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Plan Label</label>
            <input
              value={planName}
              onChange={(e) => setPlanName(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Objective Strategy</label>
            <select
              value={objectiveMode}
              onChange={(e) => setObjectiveMode(e.target.value as typeof objectiveMode)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="balanced">Balanced Priority &amp; ETA</option>
              <option value="fastest">Fastest Delivery Time (Air/Express)</option>
              <option value="max_fulfilment">Maximum Demand Fulfilment</option>
            </select>
          </div>
          <div className="flex flex-col justify-center gap-1.5 text-xs text-slate-700">
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={avoidWeather} onChange={(e) => setAvoidWeather(e.target.checked)} />
              Disruption-aware weather bypass
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={respectCompat} onChange={(e) => setRespectCompat(e.target.checked)} />
              Cold-chain &amp; hazmat compatibility rules
            </label>
          </div>
          <div className="flex items-end gap-2">
            <button
              onClick={() => runOptimizer(false)}
              disabled={optimizing}
              className="flex-1 py-2.5 px-3 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold flex items-center justify-center gap-1.5 disabled:opacity-60"
            >
              <Zap className="w-4 h-4 text-amber-400" /> {optimizing ? "Solving..." : "Simulate Plan"}
            </button>
            <button
              onClick={() => runOptimizer(true)}
              disabled={optimizing}
              className="flex-1 py-2.5 px-3 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center justify-center gap-1.5 disabled:opacity-60"
            >
              <Send className="w-3.5 h-3.5" /> Solve &amp; Dispatch
            </button>
          </div>
        </div>

        {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{error}</div>}
        {notice && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 font-medium">{notice}</div>}
      </div>

      {/* Pending & Active Emergency Demand Queue */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-bold text-slate-900">Emergency Demand Queue ({requests.length} Requests)</h3>
          <span className="text-xs text-slate-500">
            Pending: {requests.filter((r) => r.status === "pending").length} | In Transit:{" "}
            {requests.filter((r) => r.status === "in_transit").length} | Fulfilled:{" "}
            {requests.filter((r) => r.status === "fulfilled").length}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="py-2 px-3">Destination</th>
                <th className="py-2 px-3">Access</th>
                <th className="py-2 px-3">Supply Item</th>
                <th className="py-2 px-3">Requested</th>
                <th className="py-2 px-3">Allocated</th>
                <th className="py-2 px-3">Delivered</th>
                <th className="py-2 px-3">Urgency</th>
                <th className="py-2 px-3">Priority Score</th>
                <th className="py-2 px-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {requests.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-6 text-center text-slate-400">
                    No emergency supply requests recorded for this scenario yet. Click &ldquo;Add Emergency Request&rdquo; above.
                  </td>
                </tr>
              ) : (
                requests.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="py-2 px-3 font-medium text-slate-900">{r.location_name}</td>
                    <td className="py-2 px-3"><SeverityBadge value={r.accessibility_status} /></td>
                    <td className="py-2 px-3">{r.item_name}</td>
                    <td className="py-2 px-3 font-semibold">{r.quantity_requested} {r.unit}</td>
                    <td className="py-2 px-3 text-blue-700 font-medium">{r.quantity_allocated}</td>
                    <td className="py-2 px-3 text-emerald-700 font-medium">{r.quantity_delivered}</td>
                    <td className="py-2 px-3"><SeverityBadge value={r.urgency} /></td>
                    <td className="py-2 px-3 font-mono font-semibold">{r.priority_score}</td>
                    <td className="py-2 px-3"><SeverityBadge value={r.status} /></td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Generated Logistical Plan Detail */}
      {!activePlan ? (
        <div className="bg-white rounded-xl border border-dashed border-slate-300 p-8 text-center text-xs text-slate-500">
          No OR-Tools logistics plans generated for this scenario yet. Add emergency requests above and click{" "}
          <b>Simulate Plan</b> or <b>Solve &amp; Dispatch</b>.
        </div>
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-100 pb-3">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-bold text-slate-900">
                  Selected Plan: {activePlan.name}
                </h3>
                <SeverityBadge value={activePlan.status} />
                <span className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-mono">
                  {activePlan.solver_engine} • {activePlan.solve_time_ms} ms
                </span>
              </div>
              <p className="text-xs text-slate-500 mt-1">{activePlan.summary_notes}</p>
            </div>
            {activePlan.status === "draft" && (
              <button
                onClick={() => dispatchPlan(activePlan.id)}
                className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold flex items-center gap-1.5 self-start"
              >
                <Send className="w-3.5 h-3.5" /> Commit &amp; Dispatch This Plan
              </button>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                <tr>
                  <th className="py-2 px-3">Supply Warehouse</th>
                  <th className="py-2 px-3">Destination</th>
                  <th className="py-2 px-3">Vehicle &amp; Mode</th>
                  <th className="py-2 px-3">Resource</th>
                  <th className="py-2 px-3">Qty Allocated</th>
                  <th className="py-2 px-3">Route Corridor</th>
                  <th className="py-2 px-3">Est. Time</th>
                  <th className="py-2 px-3">Priority</th>
                  <th className="py-2 px-3">Expected Fulfilment</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {activePlan.allocations.map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50">
                    <td className="py-2 px-3 font-medium text-slate-900">{a.warehouse_name}</td>
                    <td className="py-2 px-3">{a.location_name}</td>
                    <td className="py-2 px-3">
                      <span className="font-semibold text-slate-800">{a.vehicle_callsign}</span>{" "}
                      <span className="uppercase text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                        {a.route_mode}
                      </span>
                    </td>
                    <td className="py-2 px-3">{a.item_name}</td>
                    <td className="py-2 px-3 font-bold text-blue-700">{a.quantity_allocated} {a.unit}</td>
                    <td className="py-2 px-3">
                      <div>{a.route_name}</div>
                      {a.weather_risk_flag && (
                        <div className="text-[11px] text-amber-700 flex items-center gap-1 mt-0.5">
                          <ShieldAlert className="w-3 h-3" /> Weather advisory (bypass ready)
                        </div>
                      )}
                    </td>
                    <td className="py-2 px-3 font-medium">{a.estimated_time_min} min</td>
                    <td className="py-2 px-3 font-mono">{a.priority_score}</td>
                    <td className="py-2 px-3">
                      <span className="font-semibold text-emerald-700">{a.expected_fulfilment_pct}%</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Scenario Comparison */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center gap-2 mb-3">
            <GitCompare className="w-4 h-4 text-blue-600" />
            <h3 className="text-sm font-bold text-slate-900">Logistics Plan Comparison ({plans.length} Plans)</h3>
          </div>
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {plans.map((p) => (
              <div
                key={p.id}
                onClick={() => setSelectedPlanId(p.id)}
                className={`p-3 rounded-lg border cursor-pointer transition-all flex items-center justify-between ${
                  p.id === activePlan?.id
                    ? "border-blue-500 bg-blue-50/50"
                    : "border-slate-200 hover:bg-slate-50"
                }`}
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-slate-900">{p.name}</span>
                    <SeverityBadge value={p.status} />
                  </div>
                  <div className="text-[11px] text-slate-500 mt-0.5">
                    Mode: {p.objective_mode} • Vehicles: {p.vehicles_used} • Distance: {p.total_distance_km} km
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-sm font-bold text-emerald-700">{p.expected_fulfilment_rate}%</div>
                  <div className="text-[11px] text-slate-500">{p.avg_delivery_time_min} min avg</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <h3 className="text-sm font-bold text-slate-900 mb-3">Plan Trade-off: Fulfilment (%) vs Avg ETA (min)</h3>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={comparisonData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="fulfilment" name="Fulfilment %" fill="#10b981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="avgEta" name="Avg ETA (min)" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};
