import React, { useEffect, useState } from "react";
import { CheckCircle, Pause, Play, SkipForward, Truck } from "lucide-react";
import { api } from "../lib/api";
import type {
  DeliveryAllocation,
  DisasterScenario,
  RouteSegmentItem,
  ScenarioLocation,
  SocialReport,
  VehicleItem,
} from "../types";
import { LeafletMap, type MapWarehouse } from "../components/LeafletMap";
import { SeverityBadge } from "../components/SeverityBadge";

interface Props {
  scenarioId: number;
  refreshToken: number;
  simRunning: boolean;
  onToggleSim: () => void;
  onStepSim: () => void;
  onDataChanged: () => void;
}

export const LogisticsMapModule: React.FC<Props> = ({
  scenarioId,
  refreshToken,
  simRunning,
  onToggleSim,
  onStepSim,
  onDataChanged,
}) => {
  const [scenario, setScenario] = useState<DisasterScenario | null>(null);
  const [warehouses, setWarehouses] = useState<MapWarehouse[]>([]);
  const [locations, setLocations] = useState<ScenarioLocation[]>([]);
  const [vehicles, setVehicles] = useState<VehicleItem[]>([]);
  const [routes, setRoutes] = useState<RouteSegmentItem[]>([]);
  const [deliveries, setDeliveries] = useState<DeliveryAllocation[]>([]);
  const [socialReports, setSocialReports] = useState<SocialReport[]>([]);

  // Map layer toggles
  const [showRoutes, setShowRoutes] = useState(true);
  const [showSocial, setShowSocial] = useState(true);
  const [showBypasses, setShowBypasses] = useState(true);
  const [modeFilter, setModeFilter] = useState<string>("all");
  const [error, setError] = useState("");

  const loadAll = async () => {
    const [scs, whs, locs, vehs, rts, delivs, soc] = await Promise.all([
      api.get<DisasterScenario[]>("/api/scenarios"),
      api.get<MapWarehouse[]>("/api/warehouses"),
      api.get<ScenarioLocation[]>(`/api/locations?scenario_id=${scenarioId}`),
      api.get<VehicleItem[]>("/api/vehicles"),
      api.get<RouteSegmentItem[]>(`/api/logistics/routes?scenario_id=${scenarioId}`),
      api.get<DeliveryAllocation[]>(`/api/logistics/deliveries?scenario_id=${scenarioId}`),
      api.get<{ verified: SocialReport[]; unverified: SocialReport[] }>(`/api/social?scenario_id=${scenarioId}`),
    ]);
    setScenario(scs.find((s) => s.id === scenarioId) || scs[0] || null);
    setWarehouses(whs);
    setLocations(locs);
    setVehicles(vehs);
    setRoutes(rts);
    setDeliveries(delivs);
    setSocialReports([...soc.verified, ...soc.unverified]);
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, [scenarioId, refreshToken]);

  const completeDelivery = async (id: number) => {
    setError("");
    try {
      await api.post(`/api/logistics/deliveries/${id}/complete`);
      await loadAll();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to complete delivery");
    }
  };

  const toggleRouteStatus = async (seg: RouteSegmentItem) => {
    setError("");
    try {
      const nextStatus = seg.status === "open" ? "blocked" : "open";
      await api.patch(`/api/logistics/routes/${seg.id}/status?status=${nextStatus}`);
      await loadAll();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update route status");
    }
  };

  const filteredVehicles =
    modeFilter === "all" ? vehicles : vehicles.filter((v) => v.transport_mode === modeFilter);

  return (
    <div className="space-y-5">
      {/* Top Controls Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Live Logistics Command Map &amp; Fleet Telemetry</h2>
          <p className="text-xs text-slate-500">
            Real-time vehicle tracking, multi-modal routes, blocked roads, hospitals, shelters, and social incident pins.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="text-xs flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-200 cursor-pointer">
            <input type="checkbox" checked={showRoutes} onChange={(e) => setShowRoutes(e.target.checked)} />
            Corridors
          </label>
          <label className="text-xs flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-200 cursor-pointer">
            <input type="checkbox" checked={showBypasses} onChange={(e) => setShowBypasses(e.target.checked)} />
            Safe Bypasses
          </label>
          <label className="text-xs flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-200 cursor-pointer">
            <input type="checkbox" checked={showSocial} onChange={(e) => setShowSocial(e.target.checked)} />
            SOS Reports
          </label>
          <button
            onClick={onToggleSim}
            className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 ${
              simRunning ? "bg-amber-500 hover:bg-amber-600 text-white" : "bg-emerald-600 hover:bg-emerald-700 text-white"
            }`}
          >
            {simRunning ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
            {simRunning ? "Pause Live Sim" : "Start Live Sim"}
          </button>
          <button
            onClick={onStepSim}
            className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 flex items-center gap-1"
          >
            <SkipForward className="w-3.5 h-3.5" /> Step Tick
          </button>
        </div>
      </div>

      {/* Main Interactive Map */}
      {error && (
        <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{error}</div>
      )}
      <div className="bg-white rounded-xl border border-slate-200 p-3 shadow-sm">
        <LeafletMap
          center={[scenario?.center_lat ?? 26.22, scenario?.center_lng ?? 92.25]}
          zoom={9}
          heightClass="h-[460px]"
          disasterRadiusKm={scenario?.radius_km}
          disasterType={scenario?.disaster_type}
          warehouses={warehouses}
          locations={locations}
          vehicles={filteredVehicles}
          routes={showRoutes ? routes : []}
          allocations={showRoutes ? deliveries : []}
          socialReports={showSocial ? socialReports : []}
          showBypassRoutes={showBypasses}
        />
        <div className="mt-2.5 flex flex-wrap gap-4 text-[11px] text-slate-600 px-1">
          <span><b>WH</b> Warehouse</span>
          <span><b className="text-red-600">H</b> Hospital</span>
          <span><b className="text-emerald-600">S</b> Shelter</span>
          <span><b className="text-amber-600">C</b> Relief Camp</span>
          <span><b className="text-orange-600">SOS</b> Citizen Report</span>
          <span><span className="inline-block w-3 h-0.5 bg-red-600 align-middle mr-1" />Blocked Road</span>
          <span><span className="inline-block w-3 h-0.5 bg-emerald-500 align-middle mr-1" />Safe Bypass</span>
        </div>
      </div>

      {/* Active Fleet & Deliveries Split */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        {/* Vehicles Table */}
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
              <Truck className="w-4 h-4 text-blue-600" /> Multi-Modal Fleet ({filteredVehicles.length})
            </h3>
            <div className="flex gap-1 text-xs">
              {["all", "road", "water", "air"].map((m) => (
                <button
                  key={m}
                  onClick={() => setModeFilter(m)}
                  className={`px-2 py-1 rounded capitalize ${
                    modeFilter === m ? "bg-slate-900 text-white" : "bg-slate-100 text-slate-700"
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>
          </div>
          <div className="overflow-x-auto max-h-80">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200 sticky top-0">
                <tr>
                  <th className="py-2 px-2.5">Callsign &amp; Type</th>
                  <th className="py-2 px-2.5">Capacity</th>
                  <th className="py-2 px-2.5">Destination</th>
                  <th className="py-2 px-2.5">Cargo</th>
                  <th className="py-2 px-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredVehicles.map((v) => (
                  <tr key={v.id} className="hover:bg-slate-50">
                    <td className="py-2 px-2.5">
                      <div className="font-bold text-slate-900">{v.callsign}</div>
                      <div className="text-[11px] text-slate-500 capitalize">
                        {v.vehicle_type} • {v.transport_mode} ({v.organisation_code})
                      </div>
                    </td>
                    <td className="py-2 px-2.5 font-mono">{v.capacity_kg.toLocaleString()} kg</td>
                    <td className="py-2 px-2.5">
                      <div>{v.destination_name || "Staging Depot"}</div>
                      <div className="text-[10px] text-slate-400">
                        {v.current_lat.toFixed(3)}, {v.current_lng.toFixed(3)}
                      </div>
                    </td>
                    <td className="py-2 px-2.5">
                      {v.cargo_summary.length > 0
                        ? v.cargo_summary.map((c, idx) => (
                            <div key={idx} className="text-[11px] text-slate-700">
                              {c.quantity} {c.unit} {c.item_name}
                            </div>
                          ))
                        : <span className="text-slate-400">Standby</span>}
                    </td>
                    <td className="py-2 px-2.5">
                      <SeverityBadge value={v.status} />
                      {v.progress_pct > 0 && (
                        <div className="w-16 bg-slate-200 rounded-full h-1.5 mt-1">
                          <div className="bg-blue-600 h-1.5 rounded-full" style={{ width: `${v.progress_pct}%` }} />
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Deliveries & Road Corridors */}
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-4">
          <h3 className="text-sm font-bold text-slate-900">Active &amp; Completed Deliveries ({deliveries.length})</h3>
          <div className="overflow-x-auto max-h-48">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200 sticky top-0">
                <tr>
                  <th className="py-1.5 px-2">Shipment</th>
                  <th className="py-1.5 px-2">Vehicle</th>
                  <th className="py-1.5 px-2">ETA</th>
                  <th className="py-1.5 px-2">Status</th>
                  <th className="py-1.5 px-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {deliveries.map((d) => (
                  <tr key={d.id}>
                    <td className="py-1.5 px-2">
                      <div className="font-semibold text-slate-900">
                        {d.quantity_allocated} &times; {d.item_name}
                      </div>
                      <div className="text-[11px] text-slate-500">
                        {d.warehouse_name} &rarr; {d.location_name}
                      </div>
                    </td>
                    <td className="py-1.5 px-2 font-mono">{d.vehicle_callsign}</td>
                    <td className="py-1.5 px-2">{d.estimated_time_min}m</td>
                    <td className="py-1.5 px-2">
                      <SeverityBadge value={d.status} />
                    </td>
                    <td className="py-1.5 px-2">
                      {d.status !== "delivered" && (
                        <button
                          onClick={() => completeDelivery(d.id)}
                          className="text-[11px] font-semibold text-emerald-700 hover:text-emerald-800 flex items-center gap-1"
                        >
                          <CheckCircle className="w-3.5 h-3.5" /> Complete
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="pt-2 border-t border-slate-100">
            <h4 className="text-xs font-bold text-slate-700 mb-2">Corridor Status (Click to Simulate Road Block / Reopen)</h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-32 overflow-y-auto">
              {routes.map((r) => (
                <div key={r.id} className="p-2 rounded-lg border border-slate-200 flex items-center justify-between gap-2 text-xs">
                  <div className="truncate">
                    <div className="font-medium text-slate-800 truncate">{r.name}</div>
                    <div className="text-[10px] text-slate-500">{r.mode.toUpperCase()} • {r.distance_km} km</div>
                  </div>
                  <button
                    onClick={() => toggleRouteStatus(r)}
                    className="shrink-0"
                    title="Toggle Blocked / Open"
                  >
                    <SeverityBadge value={r.status} />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
