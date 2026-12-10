import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  Bot,
  Boxes,
  CheckCircle2,
  Clock,
  CloudLightning,
  Cpu,
  History,
  MapPin,
  Network,
  Play,
  ShieldAlert,
  ShieldCheck,
  SkipForward,
  Truck,
  Users,
  XCircle,
} from "lucide-react";
import { api } from "../lib/api";
import type { AgentMissionRun, WeatherZone } from "../types";
import { SeverityBadge } from "../components/SeverityBadge";

interface Props {
  scenarioId: number;
  refreshToken: number;
  onDataChanged: () => void;
}

const AGENT_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  "Weather Agent": CloudLightning,
  "Demand Agent": Users,
  "Supply Agent": Boxes,
  "Vehicle Agent": Truck,
  "Route Agent": MapPin,
  "Coordinator Agent": Cpu,
};

function getMessageStyle(msgType: string): { border: string; badge: string; label: string } {
  switch (msgType) {
    case "alert":
      return {
        border: "border-l-4 border-l-rose-500 bg-rose-50/40 border-slate-200",
        badge: "bg-rose-100 text-rose-800 border border-rose-200",
        label: "Hazard Alert",
      };
    case "constraint":
      return {
        border: "border-l-4 border-l-amber-500 bg-amber-50/40 border-slate-200",
        badge: "bg-amber-100 text-amber-800 border border-amber-200",
        label: "Constraint",
      };
    case "conflict_resolution":
      return {
        border: "border-l-4 border-l-indigo-600 bg-indigo-50/40 border-slate-200",
        badge: "bg-indigo-100 text-indigo-800 border border-indigo-200",
        label: "Coordinator Decision",
      };
    case "request":
      return {
        border: "border-l-4 border-l-blue-500 bg-blue-50/40 border-slate-200",
        badge: "bg-blue-100 text-blue-800 border border-blue-200",
        label: "Coordination Request",
      };
    default:
      return {
        border: "border-l-4 border-l-sky-500 bg-sky-50/30 border-slate-200",
        badge: "bg-sky-100 text-sky-800 border border-sky-200",
        label: "Agent Analysis",
      };
  }
}

function getAuditStyle(actor: string, action: string): { card: string; badge: string; category: string } {
  if (action === "HUMAN_APPROVED") {
    return {
      card: "border-l-4 border-l-emerald-600 bg-emerald-50/50 border-emerald-200",
      badge: "bg-emerald-100 text-emerald-800 border border-emerald-300",
      category: "Human Approval",
    };
  }
  if (action === "HUMAN_REJECTED" || action === "DISPATCH_BLOCKED" || actor.includes("Safety Gate")) {
    return {
      card: "border-l-4 border-l-rose-600 bg-rose-50/50 border-rose-200",
      badge: "bg-rose-100 text-rose-800 border border-rose-300",
      category: action === "DISPATCH_BLOCKED" ? "Human Approval Gate" : "Human Rejection",
    };
  }
  if (actor.includes("Human")) {
    return {
      card: "border-l-4 border-l-emerald-600 bg-emerald-50/40 border-emerald-200",
      badge: "bg-emerald-100 text-emerald-800 border border-emerald-200",
      category: "Human Event",
    };
  }
  if (actor === "Coordinator Agent") {
    return {
      card: "border-l-4 border-l-indigo-600 bg-indigo-50/40 border-indigo-200",
      badge: "bg-indigo-100 text-indigo-800 border border-indigo-200",
      category: "Coordinator Decision",
    };
  }
  return {
    card: "border-l-4 border-l-sky-500 bg-sky-50/30 border-slate-200",
    badge: "bg-sky-100 text-sky-800 border border-sky-200",
    category: "Agent Analysis",
  };
}

export const AgentCenterModule: React.FC<Props> = ({
  scenarioId,
  refreshToken,
  onDataChanged,
}) => {
  const [missions, setMissions] = useState<AgentMissionRun[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [zones, setZones] = useState<WeatherZone[]>([]);
  const [loading, setLoading] = useState(true);
  const [triggering, setTriggering] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Trigger Flood Warning Controls
  const [zoneName, setZoneName] = useState("");
  const [rainfall, setRainfall] = useState(68);
  const [windSpeed, setWindSpeed] = useState(52);
  const [warningMsg, setWarningMsg] = useState(
    "Flash flood warning: Brahmaputra tributaries rising rapidly near low-lying relief camps."
  );

  // Human Approval Form
  const [reviewer, setReviewer] = useState("Ops Commander");
  const [reviewNotes, setReviewNotes] = useState("");
  const [actionBusy, setActionBusy] = useState(false);

  const loadData = async () => {
    try {
      const [ms, wRes] = await Promise.all([
        api.get<AgentMissionRun[]>(`/api/agents/missions?scenario_id=${scenarioId}`),
        api.get<{ zones: WeatherZone[] }>(`/api/weather?scenario_id=${scenarioId}`),
      ]);
      setMissions(ms);
      setZones(wRes.zones);
      if (wRes.zones.length > 0 && !zoneName) {
        setZoneName(wRes.zones[0].zone_name);
      }
      if (ms.length > 0 && (!selectedId || !ms.some((m) => m.id === selectedId))) {
        setSelectedId(ms[0].id);
      } else if (ms.length === 0) {
        setSelectedId(null);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load agent missions");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [scenarioId, refreshToken]);

  const triggerAgents = async (triggerType: "flood_warning" | "manual_command") => {
    setTriggering(true);
    setError("");
    setNotice("");
    try {
      const created = await api.post<AgentMissionRun>("/api/agents/trigger", {
        scenario_id: scenarioId,
        trigger_type: triggerType,
        zone_name: triggerType === "flood_warning" ? zoneName || undefined : undefined,
        rainfall_mm_hr: triggerType === "flood_warning" ? rainfall : undefined,
        wind_speed_kmh: triggerType === "flood_warning" ? windSpeed : undefined,
        warning_message: triggerType === "flood_warning" ? warningMsg : undefined,
        timeout_seconds: 12.0,
      });
      setMissions((prev) => [created, ...prev.filter((m) => m.id !== created.id)]);
      setSelectedId(created.id);
      setNotice(
        `6-agent coordination completed in ${created.total_execution_ms} ms. Plan #${created.logistics_plan_id ?? "-"} is held pending explicit human approval.`
      );
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to trigger autonomous coordination");
    } finally {
      setTriggering(false);
    }
  };

  const handleApprove = async (missionId: number) => {
    setActionBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post(`/api/agents/missions/${missionId}/approve`, {
        reviewed_by: reviewer.trim() || "Ops Commander",
        review_notes: reviewNotes.trim() || "Approved for immediate multi-modal fleet dispatch.",
        dispatch_immediately: true,
      });
      setReviewNotes("");
      setNotice("Human approval recorded and coordinated relief plan dispatched to live fleet.");
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Approval failed");
    } finally {
      setActionBusy(false);
    }
  };

  const handleReject = async (missionId: number) => {
    if (reviewNotes.trim().length < 3) {
      setError("Please enter a brief rejection reason (min 3 characters) in the review notes field.");
      return;
    }
    setActionBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post(`/api/agents/missions/${missionId}/reject`, {
        reviewed_by: reviewer.trim() || "Ops Commander",
        review_notes: reviewNotes.trim(),
      });
      setReviewNotes("");
      setNotice("Coordinated relief plan rejected. Zero vehicles or warehouse stocks were modified.");
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Rejection failed");
    } finally {
      setActionBusy(false);
    }
  };

  const testBlockedDispatch = async (missionId: number) => {
    setError("");
    setNotice("");
    try {
      await api.post(`/api/agents/missions/${missionId}/dispatch`);
    } catch (err: unknown) {
      setNotice(`Safety Gate Verified: ${err instanceof Error ? err.message : "Blocked without human approval"}`);
      await loadData();
    }
  };

  const stepDeliverySim = async () => {
    setActionBusy(true);
    setError("");
    try {
      await api.post("/api/simulation/step");
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to step simulation");
    } finally {
      setActionBusy(false);
    }
  };

  const completeDelivery = async (deliveryId: number) => {
    setActionBusy(true);
    setError("");
    try {
      await api.post(`/api/logistics/deliveries/${deliveryId}/complete`);
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to complete delivery");
    } finally {
      setActionBusy(false);
    }
  };

  const activeMission = missions.find((m) => m.id === selectedId) || missions[0] || null;

  return (
    <div className="space-y-6">
      {/* Header & Flood Warning Trigger Panel */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Bot className="w-5 h-5 text-blue-600" />
              <h2 className="text-lg font-bold text-slate-900">
                Autonomous Multi-Agent Coordination Command Center
              </h2>
              <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 border border-amber-200">
                SIMULATED OPERATIONAL TELEMETRY
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              Six specialized agents (Weather, Demand, Supply, Vehicle, Route, Coordinator) asynchronously analyze live database records and require explicit human approval before dispatch.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => triggerAgents("manual_command")}
              disabled={triggering}
              className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-semibold flex items-center gap-1.5 disabled:opacity-60"
            >
              <Play className="w-3.5 h-3.5 text-blue-600" />
              {triggering ? "Coordinating..." : "Run 6-Agent Assessment"}
            </button>
            <button
              onClick={() => triggerAgents("flood_warning")}
              disabled={triggering}
              className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5 disabled:opacity-60"
            >
              <CloudLightning className="w-4 h-4" />
              {triggering ? "Executing Agents..." : "Trigger Flood Warning Pipeline"}
            </button>
          </div>
        </div>

        {/* Flood Warning Parameters */}
        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 pt-3 border-t border-slate-100 text-xs">
          <div>
            <label className="block font-semibold text-slate-600 mb-1">Target Weather Sector</label>
            <select
              value={zoneName}
              onChange={(e) => setZoneName(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 bg-white"
            >
              {zones.length === 0 && <option value="">Core Flood Zone</option>}
              {zones.map((z) => (
                <option key={z.id} value={z.zone_name}>{z.zone_name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-semibold text-slate-600 mb-1">Flood Rainfall (mm/hr)</label>
            <input
              type="number"
              min={0}
              max={200}
              value={rainfall}
              onChange={(e) => setRainfall(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-600 mb-1">Wind Gusts (km/h)</label>
            <input
              type="number"
              min={0}
              max={220}
              value={windSpeed}
              onChange={(e) => setWindSpeed(Number(e.target.value))}
              className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
          </div>
          <div>
            <label className="block font-semibold text-slate-600 mb-1">Incoming Warning Message</label>
            <input
              value={warningMsg}
              onChange={(e) => setWarningMsg(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5"
            />
          </div>
        </div>

        {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{error}</div>}
        {notice && <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 font-medium">{notice}</div>}
      </div>

      {/* Mission Switcher Bar */}
      {missions.length > 0 && (
        <div className="flex items-center gap-2 overflow-x-auto pb-1">
          <span className="text-xs font-semibold text-slate-500 flex items-center gap-1 shrink-0">
            <History className="w-3.5 h-3.5" /> Mission Runs:
          </span>
          {missions.map((m) => (
            <button
              key={m.id}
              onClick={() => setSelectedId(m.id)}
              className={`px-3 py-1.5 rounded-lg border text-xs font-medium shrink-0 flex items-center gap-2 ${
                m.id === activeMission?.id
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
              }`}
            >
              <span>Mission #{m.id} ({m.trigger_type.replace("_", " ")})</span>
              <SeverityBadge value={m.status} />
            </button>
          ))}
        </div>
      )}

      {loading && !activeMission ? (
        <div className="p-8 text-center text-slate-500 text-sm">Loading multi-agent telemetry...</div>
      ) : !activeMission ? (
        <div className="bg-white rounded-xl border border-dashed border-slate-300 p-10 text-center space-y-3">
          <Bot className="w-10 h-10 text-blue-500 mx-auto" />
          <h3 className="text-sm font-bold text-slate-900">No Autonomous Coordination Missions Executed Yet</h3>
          <p className="text-xs text-slate-500 max-w-lg mx-auto">
            Click <b>Trigger Flood Warning Pipeline</b> above (or launch a new disaster scenario) to execute all 6 autonomous agents on live database state and generate a coordinated relief plan for human review.
          </p>
        </div>
      ) : (
        <>
          {/* Human Approval Gate Banner */}
          <div
            className={`rounded-xl border p-4 shadow-sm flex flex-col gap-3 ${
              activeMission.status === "awaiting_approval"
                ? "bg-amber-50/90 border-amber-300"
                : activeMission.status === "approved_dispatched" || activeMission.status === "completed"
                  ? "bg-emerald-50/70 border-emerald-200"
                  : "bg-red-50/70 border-red-200"
            }`}
          >
            <div className="space-y-1">
              <div className="flex items-center gap-2 flex-wrap">
                {activeMission.status === "awaiting_approval" ? (
                  <ShieldAlert className="w-5 h-5 text-amber-700" />
                ) : (
                  <ShieldCheck className="w-5 h-5 text-emerald-700" />
                )}
                <span className="text-sm font-bold text-slate-900">
                  Mission #{activeMission.id} — {activeMission.trigger_summary}
                </span>
                <SeverityBadge value={activeMission.status} />
                <span className="text-xs font-mono text-slate-600">
                  Total Pipeline: {activeMission.total_execution_ms} ms
                </span>
              </div>
              <p className="text-xs text-slate-700">
                {activeMission.coordination_summary} • Source: <b>{activeMission.data_provenance}</b>
              </p>
              {activeMission.reviewed_by && (
                <p className="text-[11px] text-slate-600">
                  Reviewed by <b>{activeMission.reviewed_by}</b>: &ldquo;{activeMission.review_notes}&rdquo;
                </p>
              )}
            </div>

            {activeMission.status === "awaiting_approval" && (
              <div className="flex flex-wrap items-stretch sm:items-center gap-2 pt-2 border-t border-amber-200/80">
                <input
                  value={reviewer}
                  onChange={(e) => setReviewer(e.target.value)}
                  placeholder="Reviewer Name"
                  className="rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 text-xs w-full sm:w-36"
                />
                <input
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  placeholder="Approval / Rejection notes..."
                  className="rounded-lg border border-amber-300 bg-white px-2.5 py-1.5 text-xs w-full sm:w-56 flex-1 max-w-sm"
                />
                <button
                  onClick={() => handleApprove(activeMission.id)}
                  disabled={actionBusy}
                  className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold flex items-center justify-center gap-1.5 disabled:opacity-60"
                >
                  <CheckCircle2 className="w-4 h-4" /> Approve &amp; Dispatch
                </button>
                <button
                  onClick={() => handleReject(activeMission.id)}
                  disabled={actionBusy}
                  className="px-3 py-2 rounded-lg bg-red-600 hover:bg-red-700 text-white text-xs font-semibold flex items-center justify-center gap-1.5 disabled:opacity-60"
                >
                  <XCircle className="w-4 h-4" /> Reject
                </button>
                <button
                  onClick={() => testBlockedDispatch(activeMission.id)}
                  disabled={actionBusy}
                  className="px-2.5 py-2 rounded-lg border border-amber-400 bg-white text-amber-900 text-[11px] font-semibold hover:bg-amber-100 disabled:opacity-60"
                  title="Verify that unapproved dispatch is blocked"
                >
                  Verify Safety Gate
                </button>
              </div>
            )}
          </div>

          {/* 6 Autonomous Agents Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {activeMission.steps.map((step) => {
              const Icon = AGENT_ICONS[step.agent_name] || Bot;
              const isCoordinator = step.agent_name === "Coordinator Agent";
              return (
                <div
                  key={step.id}
                  className={`bg-white rounded-xl border p-4 shadow-sm flex flex-col justify-between space-y-3 ${
                    isCoordinator
                      ? "border-indigo-300 ring-1 ring-indigo-100"
                      : "border-slate-200"
                  }`}
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <div
                          className={`p-2 rounded-lg ${
                            isCoordinator
                              ? "bg-indigo-950 text-indigo-300"
                              : "bg-slate-900 text-sky-400"
                          }`}
                        >
                          <Icon className="w-4 h-4" />
                        </div>
                        <div>
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <h3 className="text-sm font-bold text-slate-900">{step.agent_name}</h3>
                            <span
                              className={`text-[9px] font-bold uppercase px-1.5 py-0.5 rounded ${
                                isCoordinator
                                  ? "bg-indigo-100 text-indigo-800"
                                  : "bg-sky-100 text-sky-800"
                              }`}
                            >
                              {isCoordinator ? "Coordinator" : "Specialist"}
                            </span>
                          </div>
                          <p className="text-[11px] text-slate-500">{step.agent_role}</p>
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <SeverityBadge value={step.status} />
                        <div className="text-[11px] font-mono text-slate-500 mt-1 flex items-center justify-end gap-1 whitespace-nowrap">
                          <Clock className="w-3 h-3" /> {step.execution_time_ms} ms
                          {step.retry_count > 0 && ` • ${step.retry_count} retry`}
                        </div>
                      </div>
                    </div>

                    <div className="mt-3 space-y-2.5 text-xs">
                      <div className="p-2.5 rounded-lg bg-sky-50/40 border border-sky-100">
                        <div className="text-[10px] font-bold uppercase text-sky-700 mb-1">Agent Analysis &amp; Findings</div>
                        <ul className="space-y-1 text-slate-700 list-disc pl-4">
                          {step.findings.map((f, i) => (
                            <li key={i}>{f}</li>
                          ))}
                        </ul>
                      </div>
                      <div
                        className={`p-2.5 rounded-lg border ${
                          isCoordinator
                            ? "bg-indigo-50/50 border-indigo-100"
                            : "bg-slate-50 border-slate-200/70"
                        }`}
                      >
                        <div
                          className={`text-[10px] font-bold uppercase mb-1 ${
                            isCoordinator ? "text-indigo-700" : "text-blue-700"
                          }`}
                        >
                          {isCoordinator ? "Coordinator Decisions" : "Agent Decisions"}
                        </div>
                        <ul className="space-y-1 text-slate-800 font-medium list-disc pl-4">
                          {step.decisions.map((d, i) => (
                            <li key={i}>{d}</li>
                          ))}
                        </ul>
                      </div>
                      {step.warnings.length > 0 && (
                        <div className="p-2 rounded bg-amber-50 border border-amber-200 text-[11px] text-amber-900">
                          {step.warnings.join(" | ")}
                        </div>
                      )}
                      {step.error_message && (
                        <div className="p-2 rounded bg-red-50 border border-red-200 text-[11px] text-red-700">
                          {step.error_message}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Agent-to-Agent Coordination & Proposed Relief Plan */}
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
            {/* Inter-Agent Message Bus */}
            <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                    <Network className="w-4 h-4 text-blue-600" /> Inter-Agent Message Bus ({activeMission.agent_messages.length})
                  </h3>
                  <p className="text-[11px] text-slate-500">Structured handoffs between agents</p>
                </div>
              </div>
              <div className="space-y-2.5 max-h-[420px] overflow-y-auto pr-1">
                {activeMission.agent_messages.map((msg, idx) => {
                  const ms = getMessageStyle(msg.message_type);
                  return (
                    <div key={idx} className={`p-3 rounded-lg border text-xs space-y-1.5 ${ms.border}`}>
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <span className="font-bold text-slate-900 flex items-center gap-1 flex-wrap">
                          <span>{msg.sender}</span>
                          <ArrowRight className="w-3 h-3 text-blue-600 shrink-0" />
                          <span>{msg.recipient}</span>
                        </span>
                        <span className={`text-[10px] uppercase px-1.5 py-0.5 rounded font-semibold whitespace-nowrap ${ms.badge}`}>
                          {ms.label}
                        </span>
                      </div>
                      <p className="text-slate-700 leading-relaxed">{msg.summary}</p>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Proposed Coordinated Relief Plan */}
            <div className="xl:col-span-2 bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">
                    Proposed Coordinated Relief Plan ({activeMission.proposed_plan.plan_name || "Draft"})
                  </h3>
                  <p className="text-xs text-slate-500">
                    Objective: <b>{activeMission.proposed_plan.objective_mode || "-"}</b> • Fulfilment:{" "}
                    <b>{activeMission.proposed_plan.expected_fulfilment_rate ?? 0}%</b> • Vehicles:{" "}
                    <b>{activeMission.proposed_plan.vehicles_used ?? 0}</b>
                  </p>
                </div>
                {activeMission.proposed_plan.affected_zones && activeMission.proposed_plan.affected_zones.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {activeMission.proposed_plan.affected_zones.map((z, idx) => (
                      <span key={idx} className="text-[10px] px-2 py-0.5 rounded bg-rose-50 border border-rose-200 text-rose-800 font-semibold">
                        {z.zone_name} ({z.rainfall_mm_hr}mm/h)
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {/* Affected Locations, Selected Vehicles & Proposed Routes Summary */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-[11px]">
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="font-bold text-slate-700 uppercase text-[10px] mb-1.5">
                    Affected Locations ({activeMission.proposed_plan.affected_locations?.length ?? 0})
                  </div>
                  <div className="space-y-1 text-slate-700">
                    {(activeMission.proposed_plan.affected_locations || []).map((loc) => (
                      <div key={loc.id} className="leading-snug">
                        • <b>{loc.name}</b> <span className="text-slate-500">({loc.accessibility_status.replace("_", " ")})</span>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="font-bold text-slate-700 uppercase text-[10px] mb-1.5">
                    Selected Vehicles ({activeMission.proposed_plan.selected_vehicles?.length ?? 0})
                  </div>
                  <div className="space-y-1 text-slate-700">
                    {(activeMission.proposed_plan.selected_vehicles || []).map((v) => (
                      <div key={v.id} className="leading-snug">
                        • <span className="font-mono font-semibold whitespace-nowrap">{v.callsign}</span>{" "}
                        <span className="text-slate-500">({v.vehicle_type}, {v.capacity_kg.toLocaleString()} kg)</span>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="font-bold text-slate-700 uppercase text-[10px] mb-1.5">
                    Proposed Routes ({activeMission.proposed_plan.proposed_routes?.length ?? 0})
                  </div>
                  <div className="space-y-1 text-slate-700 max-h-28 overflow-y-auto pr-1">
                    {(activeMission.proposed_plan.proposed_routes || []).map((rt, idx) => (
                      <div key={idx} className="leading-snug">
                        • {rt.route_name} <span className="text-slate-500 whitespace-nowrap">({rt.distance_km} km, {rt.eta_min}m)</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              <div className="overflow-x-auto max-h-80 rounded-lg border border-slate-200">
                <table className="w-full text-xs text-left border-collapse">
                  <thead className="bg-slate-50 text-slate-600 border-b border-slate-200 sticky top-0">
                    <tr>
                      <th className="py-2.5 px-3 font-semibold">Origin Depot</th>
                      <th className="py-2.5 px-3 font-semibold">Destination</th>
                      <th className="py-2.5 px-3 font-semibold min-w-[180px]">Supply &amp; Qty</th>
                      <th className="py-2.5 px-3 font-semibold whitespace-nowrap">Vehicle / Mode</th>
                      <th className="py-2.5 px-3 font-semibold min-w-[200px]">Selected Route</th>
                      <th className="py-2.5 px-3 font-semibold text-right whitespace-nowrap">ETA</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(activeMission.proposed_plan.allocations || []).map((a) => (
                      <tr key={a.allocation_id} className="hover:bg-slate-50">
                        <td className="py-2.5 px-3 font-medium text-slate-900">{a.warehouse}</td>
                        <td className="py-2.5 px-3">{a.destination}</td>
                        <td className="py-2.5 px-3 font-bold text-blue-700">
                          {a.quantity} {a.unit} {a.item}
                        </td>
                        <td className="py-2.5 px-3 whitespace-nowrap">
                          <span className="font-mono font-semibold px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200">
                            {a.vehicle}
                          </span>{" "}
                          <span className="text-slate-500">({a.mode.toUpperCase()})</span>
                        </td>
                        <td className="py-2.5 px-3">{a.route}</td>
                        <td className="py-2.5 px-3 text-right font-mono whitespace-nowrap">{a.eta_min} min</td>
                      </tr>
                    ))}
                    {(!activeMission.proposed_plan.allocations || activeMission.proposed_plan.allocations.length === 0) && (
                      <tr>
                        <td colSpan={6} className="py-6 text-center text-slate-400">
                          No allocations generated in this mission.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* Execution Timeline */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                <Clock className="w-4 h-4 text-blue-600" /> Autonomous Execution Timeline
              </h3>
              <span className="text-xs font-mono text-slate-500">
                Total Pipeline: {activeMission.total_execution_ms} ms
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
              {activeMission.steps.map((s) => (
                <div key={s.id} className="p-2.5 rounded-lg border border-slate-200 bg-slate-50/70 text-xs space-y-1">
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-bold text-slate-900">#{s.step_order} {s.agent_name.replace(" Agent", "")}</span>
                    <SeverityBadge value={s.status} />
                  </div>
                  <div className="text-[11px] font-mono text-slate-600">{s.execution_time_ms} ms</div>
                  <div className="text-[10px] text-slate-400">
                    {s.started_at ? new Date(s.started_at).toLocaleTimeString() : "-"} &rarr;{" "}
                    {s.completed_at ? new Date(s.completed_at).toLocaleTimeString() : "-"}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Live Execution Tracking & Audit Log */}
          <div className="grid grid-cols-1 2xl:grid-cols-12 gap-5">
            {/* Live Delivery Tracking */}
            <div className="2xl:col-span-7 bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">
                    Post-Approval Delivery Execution ({activeMission.live_deliveries.length})
                  </h3>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Completed: <b>{activeMission.live_deliveries.filter((d) => d.status === "delivered").length}</b> •{" "}
                    In Transit: <b>{activeMission.live_deliveries.filter((d) => d.status === "in_transit" || d.status === "delayed").length}</b> •{" "}
                    Pending Approval: <b>{activeMission.live_deliveries.filter((d) => d.status === "scheduled").length}</b>
                  </p>
                </div>
                {activeMission.human_decision === "approved" && (
                  <button
                    onClick={stepDeliverySim}
                    disabled={actionBusy}
                    className="px-3.5 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold flex items-center gap-1.5 disabled:opacity-60 self-start sm:self-auto whitespace-nowrap"
                  >
                    <SkipForward className="w-3.5 h-3.5" /> Step Delivery Tick
                  </button>
                )}
              </div>
              <div className="overflow-x-auto max-h-[420px] rounded-lg border border-slate-200">
                <table className="w-full text-xs text-left border-collapse">
                  <thead className="bg-slate-50 text-slate-600 border-b border-slate-200 sticky top-0 z-10">
                    <tr>
                      <th className="py-2.5 px-3.5 font-semibold min-w-[260px]">Shipment &amp; Route</th>
                      <th className="py-2.5 px-3.5 font-semibold whitespace-nowrap">Vehicle ID</th>
                      <th className="py-2.5 px-3.5 font-semibold whitespace-nowrap">Progress</th>
                      <th className="py-2.5 px-3.5 font-semibold whitespace-nowrap">Status</th>
                      <th className="py-2.5 px-3.5 font-semibold text-right whitespace-nowrap">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {activeMission.live_deliveries.length === 0 ? (
                      <tr>
                        <td colSpan={5} className="py-8 text-center text-slate-400">
                          No delivery records linked to this mission yet.
                        </td>
                      </tr>
                    ) : (
                      activeMission.live_deliveries.map((d) => (
                        <tr key={d.id} className="hover:bg-slate-50/80 transition-colors">
                          <td className="py-3 px-3.5 align-top">
                            <div className="font-semibold text-slate-900 leading-snug">
                              {d.quantity.toLocaleString()} &times; {d.item}
                            </div>
                            <div className="text-[11px] text-slate-600 mt-1 leading-snug">
                              {d.warehouse} <span className="text-slate-400">&rarr;</span> {d.destination}
                            </div>
                          </td>
                          <td className="py-3 px-3.5 align-middle whitespace-nowrap">
                            <div className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md bg-slate-100 border border-slate-200 font-mono font-semibold text-slate-900 whitespace-nowrap">
                              {d.vehicle}
                            </div>
                            <div className="text-[10px] uppercase tracking-wide text-slate-500 mt-1 whitespace-nowrap">
                              {d.mode} • ETA {d.eta_min}m
                            </div>
                          </td>
                          <td className="py-3 px-3.5 align-middle whitespace-nowrap">
                            <div className="flex items-center gap-2">
                              <div className="w-16 bg-slate-200 rounded-full h-1.5 overflow-hidden">
                                <div
                                  className={`h-1.5 rounded-full transition-all ${
                                    d.status === "delivered" ? "bg-emerald-600" : "bg-blue-600"
                                  }`}
                                  style={{ width: `${d.progress_pct}%` }}
                                />
                              </div>
                              <span className="font-mono font-semibold text-slate-700 tabular-nums">
                                {d.progress_pct}%
                              </span>
                            </div>
                          </td>
                          <td className="py-3 px-3.5 align-middle whitespace-nowrap">
                            <SeverityBadge value={d.status} />
                          </td>
                          <td className="py-3 px-3.5 align-middle text-right whitespace-nowrap">
                            {d.status === "in_transit" || d.status === "delayed" ? (
                              <button
                                onClick={() => completeDelivery(d.id)}
                                disabled={actionBusy}
                                className="px-2.5 py-1 rounded-md bg-emerald-50 border border-emerald-200 text-[11px] font-semibold text-emerald-700 hover:bg-emerald-100 disabled:opacity-60 whitespace-nowrap"
                              >
                                Complete
                              </button>
                            ) : (
                              <span className="text-[11px] text-slate-500 font-medium whitespace-nowrap">
                                {d.status === "scheduled" ? "Awaiting approval" : "Settled"}
                              </span>
                            )}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Immutable Audit Log */}
            <div className="2xl:col-span-5 bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <h3 className="text-sm font-bold text-slate-900">
                    Agent Decision &amp; Execution Audit Trail ({activeMission.audit_logs.length})
                  </h3>
                </div>
                <div className="flex flex-wrap gap-2 text-[10px] font-semibold">
                  <span className="px-2 py-0.5 rounded bg-sky-100 text-sky-800 border border-sky-200">
                    Agent Analysis
                  </span>
                  <span className="px-2 py-0.5 rounded bg-indigo-100 text-indigo-800 border border-indigo-200">
                    Coordinator Decision
                  </span>
                  <span className="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 border border-emerald-200">
                    Human Approval
                  </span>
                  <span className="px-2 py-0.5 rounded bg-rose-100 text-rose-800 border border-rose-200">
                    Safety Gate / Rejection
                  </span>
                </div>
              </div>
              <div className="space-y-3 max-h-[420px] overflow-y-auto pr-1.5">
                {activeMission.audit_logs.map((log) => {
                  const st = getAuditStyle(log.actor, log.action);
                  return (
                    <div key={log.id} className={`p-3.5 rounded-lg border text-xs space-y-2 ${st.card}`}>
                      <div className="flex items-start justify-between gap-2 flex-wrap">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-bold text-slate-900">{log.actor}</span>
                          <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full whitespace-nowrap ${st.badge}`}>
                            {st.category}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-white/80 border border-slate-200 text-slate-700 whitespace-nowrap">
                            {log.action}
                          </span>
                        </div>
                      </div>
                      <p className="text-slate-700 leading-relaxed">{log.decision_detail}</p>
                      {log.created_at && (
                        <div className="text-[10px] font-mono text-slate-400">
                          Recorded: {new Date(log.created_at).toLocaleString()}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
