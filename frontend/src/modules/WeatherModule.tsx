import React, { useEffect, useState } from "react";
import { CloudLightning, CloudRain, Navigation, Sun, Wind } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import type { WeatherZone } from "../types";
import { SeverityBadge } from "../components/SeverityBadge";

interface Props {
  scenarioId: number;
  refreshToken: number;
  onDataChanged: () => void;
}

interface WeatherResponse {
  zones: WeatherZone[];
  disrupted_routes: {
    route_id: number;
    route_name: string;
    mode: string;
    status: string;
    risk_level: string;
    zone_name: string;
    rainfall_mm_hr: number;
    has_bypass: boolean;
  }[];
  recommendations: {
    route_id: number;
    route_name: string;
    issue: string;
    recommended_action: string;
  }[];
}

export const WeatherModule: React.FC<Props> = ({ scenarioId, refreshToken, onDataChanged }) => {
  const [data, setData] = useState<WeatherResponse | null>(null);
  const [selectedZoneId, setSelectedZoneId] = useState<number | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const loadData = async () => {
    const res = await api.get<WeatherResponse>(`/api/weather?scenario_id=${scenarioId}`);
    setData(res);
    if (res.zones.length > 0 && !res.zones.some((z) => z.id === selectedZoneId)) {
      setSelectedZoneId(res.zones[0].id);
    } else if (res.zones.length === 0) {
      setSelectedZoneId(null);
    }
  };

  useEffect(() => {
    loadData().catch(() => {});
  }, [scenarioId, refreshToken]);

  const simulateStorm = async (rainDelta: number, windDelta: number) => {
    setNotice("");
    setError("");
    try {
      await api.post("/api/weather/simulate-shift", {
        scenario_id: scenarioId,
        intensity_delta_mm: rainDelta,
        wind_delta_kmh: windDelta,
      });
      setNotice(
        rainDelta > 0
          ? "Simulated cloudburst surge applied — route hazards & flood warnings recalculated."
          : "Weather stabilization simulated across active sectors."
      );
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Weather simulation failed");
    }
  };

  const applyBypass = async (routeId: number) => {
    setError("");
    try {
      const res = await api.post<{ rerouted_allocations: number }>(`/api/weather/routes/${routeId}/apply-bypass`);
      setNotice(`Applied elevated weather-safe bypass corridor (${res.rerouted_allocations} active shipment(s) rerouted).`);
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to apply bypass route");
    }
  };

  if (!data) return <div className="p-8 text-center text-slate-500">Loading weather telemetry...</div>;

  const activeZone = data.zones.find((z) => z.id === selectedZoneId) || data.zones[0];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Meteorological &amp; Flood-Risk Logistics Analytics</h2>
          <p className="text-xs text-slate-500">
            Live rainfall, wind, flood warnings, 6-hour forecasts &amp; automated alternative route advisories.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => simulateStorm(28, 18)}
            className="px-3.5 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold flex items-center gap-1.5"
          >
            <CloudLightning className="w-4 h-4" /> Simulate Storm Surge (+28 mm/hr)
          </button>
          <button
            onClick={() => simulateStorm(-20, -12)}
            className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold flex items-center gap-1.5"
          >
            <Sun className="w-4 h-4 text-amber-500" /> Simulate Clearing
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{error}</div>
      )}
      {notice && (
        <div className="p-3 rounded-lg bg-blue-50 border border-blue-200 text-xs text-blue-800 font-medium">{notice}</div>
      )}

      {/* Sector Weather Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {data.zones.map((z) => (
          <button
            key={z.id}
            onClick={() => setSelectedZoneId(z.id)}
            className={`text-left bg-white rounded-xl border p-4 shadow-sm transition-all ${
              z.id === activeZone?.id ? "border-blue-500 ring-2 ring-blue-100" : "border-slate-200 hover:border-slate-300"
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-900">{z.zone_name}</h3>
                <p className="text-xs text-slate-500">{z.condition}</p>
              </div>
              <SeverityBadge value={z.flood_risk} />
            </div>
            <div className="grid grid-cols-3 gap-2 mt-3 pt-3 border-t border-slate-100 text-xs">
              <div className="flex items-center gap-1.5">
                <CloudRain className="w-4 h-4 text-blue-600" />
                <div>
                  <div className="text-[10px] text-slate-400">Rainfall</div>
                  <div className="font-bold">{z.rainfall_mm_hr} mm/h</div>
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <Wind className="w-4 h-4 text-amber-600" />
                <div>
                  <div className="text-[10px] text-slate-400">Wind</div>
                  <div className="font-bold">{z.wind_speed_kmh} km/h</div>
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-400">Temp / Vis</div>
                <div className="font-bold">{z.temperature_c}°C • {z.visibility_km}km</div>
              </div>
            </div>
            {z.disruption_alert && (
              <div className="mt-2.5 p-2 rounded bg-red-50 border border-red-100 text-[11px] text-red-800">
                {z.disruption_alert}
              </div>
            )}
          </button>
        ))}
      </div>

      {/* 6-Hour Forecast + Alternative Route Recommendations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {activeZone && (
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
            <h3 className="text-sm font-bold text-slate-900 mb-1">
              6-Hour Forecast: {activeZone.zone_name}
            </h3>
            <p className="text-xs text-slate-500 mb-3">Projected rainfall (mm/hr) &amp; wind gusts (km/h)</p>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={activeZone.forecast_6h}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="hour" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line type="monotone" dataKey="rainfall_mm_hr" name="Rainfall (mm/hr)" stroke="#0284c7" strokeWidth={2.5} />
                  <Line type="monotone" dataKey="wind_kmh" name="Wind (km/h)" stroke="#f59e0b" strokeWidth={2.5} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
          <h3 className="text-sm font-bold text-slate-900">
            Weather-Disrupted Corridors &amp; Alternative Route Engine ({data.recommendations.length})
          </h3>
          {data.recommendations.length === 0 ? (
            <div className="p-6 text-center text-xs text-slate-500 bg-slate-50 rounded-lg">
              No weather-disrupted road corridors detected under current conditions.
            </div>
          ) : (
            <div className="space-y-3 max-h-64 overflow-y-auto">
              {data.recommendations.map((rec) => (
                <div key={rec.route_id} className="p-3.5 rounded-lg border border-amber-200 bg-amber-50/40 text-xs space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-slate-900">{rec.route_name}</span>
                    <SeverityBadge value="flooded" />
                  </div>
                  <p className="text-slate-700">{rec.issue}</p>
                  <div className="flex items-center justify-between pt-1">
                    <span className="text-emerald-800 font-semibold">{rec.recommended_action}</span>
                    <button
                      onClick={() => applyBypass(rec.route_id)}
                      className="px-3 py-1 rounded bg-emerald-600 hover:bg-emerald-700 text-white font-semibold flex items-center gap-1"
                    >
                      <Navigation className="w-3 h-3" /> Apply Safe Reroute
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
