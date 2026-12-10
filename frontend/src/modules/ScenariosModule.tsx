import React, { useEffect, useState } from "react";
import { MapPin, Play, Plus, Rocket, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import type {
  DisasterScenario,
  OrganisationItem,
  ScenarioLocation,
  SupplyItemMeta,
} from "../types";
import { LeafletMap } from "../components/LeafletMap";
import { SeverityBadge } from "../components/SeverityBadge";

interface Props {
  activeScenarioId: number;
  onSelectScenario: (id: number) => void;
  onDataChanged: () => void;
}

export const ScenariosModule: React.FC<Props> = ({
  activeScenarioId,
  onSelectScenario,
  onDataChanged,
}) => {
  const [scenarios, setScenarios] = useState<DisasterScenario[]>([]);
  const [orgs, setOrgs] = useState<OrganisationItem[]>([]);
  const [items, setItems] = useState<SupplyItemMeta[]>([]);
  const [showBuilder, setShowBuilder] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [clickMode, setClickMode] = useState<"center" | "location" | "warehouse">("center");

  // Form state
  const [name, setName] = useState("");
  const [disasterType, setDisasterType] = useState<"flood" | "earthquake" | "wildfire" | "cyclone">("flood");
  const [severity, setSeverity] = useState<"low" | "moderate" | "high" | "critical">("high");
  const [regionName, setRegionName] = useState("");
  const [centerLat, setCenterLat] = useState(26.25);
  const [centerLng, setCenterLng] = useState(92.15);
  const [radiusKm, setRadiusKm] = useState(35);
  const [affectedPop, setAffectedPop] = useState(45000);
  const [description, setDescription] = useState("");
  const [selectedOrgIds, setSelectedOrgIds] = useState<number[]>([]);

  const [draftLocations, setDraftLocations] = useState<
    {
      name: string;
      location_type: "hospital" | "shelter" | "relief_camp" | "incident_zone";
      lat: number;
      lng: number;
      population_affected: number;
      priority_level: number;
      accessibility_status: "accessible" | "restricted" | "cut_off";
      allowed_modes: ("road" | "water" | "air")[];
    }[]
  >([]);

  const [draftSupplies, setDraftSupplies] = useState<
    { location_name: string; item_id: number; quantity_requested: number; urgency: "critical" | "high" | "medium" | "low"; deadline_hours: number }[]
  >([]);

  const [draftWarehouses, setDraftWarehouses] = useState<
    { name: string; code: string; organisation_id: number; lat: number; lng: number; capacity_tons: number }[]
  >([]);

  // Inline location & supply builder inputs
  const [newLocName, setNewLocName] = useState("");
  const [newLocType, setNewLocType] = useState<"hospital" | "shelter" | "relief_camp" | "incident_zone">("shelter");
  const [newLocAccess, setNewLocAccess] = useState<"accessible" | "restricted" | "cut_off">("accessible");
  const [newLocPop, setNewLocPop] = useState(3500);
  const [pinCoords, setPinCoords] = useState<[number, number] | null>(null);

  const loadAll = async () => {
    const [sc, o, it] = await Promise.all([
      api.get<DisasterScenario[]>("/api/scenarios"),
      api.get<OrganisationItem[]>("/api/organisations"),
      api.get<SupplyItemMeta[]>("/api/items"),
    ]);
    setScenarios(sc);
    setOrgs(o);
    setItems(it);
    if (selectedOrgIds.length === 0 && o.length > 0) {
      setSelectedOrgIds(o.slice(0, 2).map((x) => x.id));
    }
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  const handleMapClick = (lat: number, lng: number) => {
    setPinCoords([lat, lng]);
    if (clickMode === "center") {
      setCenterLat(lat);
      setCenterLng(lng);
    } else if (clickMode === "location") {
      const label = newLocName.trim() || `Emergency Site #${draftLocations.length + 1}`;
      setDraftLocations((prev) => [
        ...prev,
        {
          name: label,
          location_type: newLocType,
          lat,
          lng,
          population_affected: newLocPop,
          priority_level: newLocType === "hospital" ? 5 : 4,
          accessibility_status: newLocAccess,
          allowed_modes: newLocAccess === "cut_off" ? ["water", "air"] : ["road", "water", "air"],
        },
      ]);
      setNewLocName("");
    } else if (clickMode === "warehouse" && orgs.length > 0) {
      const idx = draftWarehouses.length + 1;
      setDraftWarehouses((prev) => [
        ...prev,
        {
          name: `Forward Staging Depot ${idx}`,
          code: `WH-SIM-${Date.now().toString().slice(-3)}${idx}`,
          organisation_id: selectedOrgIds[0] || orgs[0].id,
          lat,
          lng,
          capacity_tons: 350,
        },
      ]);
    }
  };

  const addSupplyRow = () => {
    if (items.length === 0) return;
    setDraftSupplies((prev) => [
      ...prev,
      {
        location_name: draftLocations[0]?.name || "Primary Zone",
        item_id: items[0].id,
        quantity_requested: 120,
        urgency: "high",
        deadline_hours: 10,
      },
    ]);
  };

  const submitScenario = async (launchImmediately: boolean) => {
    if (!name.trim() || !regionName.trim()) {
      setError("Scenario Name and Region Name are required.");
      return;
    }
    if (draftSupplies.length > 0 && draftLocations.length === 0) {
      setError("Please click the map in 'Add Emergency Site' mode to add at least one location for your supply requirements.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const created = await api.post<{ id: number }>("/api/scenarios", {
        name: name.trim(),
        disaster_type: disasterType,
        severity,
        region_name: regionName.trim(),
        center_lat: centerLat,
        center_lng: centerLng,
        radius_km: radiusKm,
        affected_population: affectedPop,
        participating_org_ids: selectedOrgIds,
        description,
        launch_immediately: launchImmediately,
        locations: draftLocations,
        supplies_needed: draftSupplies,
        warehouses: draftWarehouses,
      });
      setShowBuilder(false);
      setName("");
      setRegionName("");
      setDraftLocations([]);
      setDraftSupplies([]);
      setDraftWarehouses([]);
      await loadAll();
      onSelectScenario(created.id);
      onDataChanged();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to create scenario");
    } finally {
      setSaving(false);
    }
  };

  const launchScenario = async (id: number) => {
    setError("");
    try {
      await api.post(`/api/scenarios/${id}/launch`);
      await loadAll();
      onSelectScenario(id);
      onDataChanged();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to launch scenario");
    }
  };

  const deleteScenario = async (id: number) => {
    setError("");
    try {
      await api.del(`/api/scenarios/${id}`);
      await loadAll();
      onDataChanged();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to delete scenario");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Disaster Scenario Generation &amp; Management</h2>
          <p className="text-xs text-slate-500">
            Define disaster zones on the map, add hospitals/shelters, specify required supplies, warehouses &amp; agencies.
          </p>
        </div>
        <button
          onClick={() => setShowBuilder((v) => !v)}
          className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium flex items-center gap-2 self-start"
        >
          <Plus className="w-4 h-4" /> {showBuilder ? "Close Scenario Builder" : "Create New Scenario"}
        </button>
      </div>

      {showBuilder && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-5">
          <h3 className="text-sm font-bold text-slate-900 border-b border-slate-100 pb-2">
            New Disaster Scenario Builder
          </h3>
          {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{error}</div>}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Scenario Name</label>
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g., Silchar Flash Flood 2026"
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Disaster Type</label>
                  <select
                    value={disasterType}
                    onChange={(e) => setDisasterType(e.target.value as typeof disasterType)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="flood">Flood</option>
                    <option value="earthquake">Earthquake</option>
                    <option value="wildfire">Wildfire</option>
                    <option value="cyclone">Cyclone</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Severity</label>
                  <select
                    value={severity}
                    onChange={(e) => setSeverity(e.target.value as typeof severity)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  >
                    <option value="low">Low</option>
                    <option value="moderate">Moderate</option>
                    <option value="high">High</option>
                    <option value="critical">Critical</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Affected Pop.</label>
                  <input
                    type="number"
                    min={0}
                    value={affectedPop}
                    onChange={(e) => setAffectedPop(Number(e.target.value))}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Radius (km)</label>
                  <input
                    type="number"
                    min={1}
                    max={500}
                    value={radiusKm}
                    onChange={(e) => setRadiusKm(Number(e.target.value))}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Region / Corridor Name</label>
                <input
                  value={regionName}
                  onChange={(e) => setRegionName(e.target.value)}
                  placeholder="e.g., Barak Valley Basin"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Participating Organisations</label>
                <div className="flex flex-wrap gap-2">
                  {orgs.map((o) => {
                    const checked = selectedOrgIds.includes(o.id);
                    return (
                      <button
                        type="button"
                        key={o.id}
                        onClick={() =>
                          setSelectedOrgIds((prev) =>
                            checked ? prev.filter((x) => x !== o.id) : [...prev, o.id]
                          )
                        }
                        className={`px-2.5 py-1 rounded-full text-xs font-medium border ${
                          checked
                            ? "bg-blue-600 text-white border-blue-600"
                            : "bg-slate-50 text-slate-700 border-slate-300"
                        }`}
                      >
                        {o.short_code} — {o.name}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Situation Description</label>
                <textarea
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  placeholder="Operational brief and infrastructure constraints..."
                />
              </div>

              {/* Supply requests builder */}
              <div className="pt-2 border-t border-slate-100">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-semibold text-slate-700">
                    Initial Required Supplies ({draftSupplies.length})
                  </span>
                  <button
                    type="button"
                    onClick={addSupplyRow}
                    className="text-xs font-semibold text-blue-600 hover:text-blue-700"
                  >
                    + Add Supply Requirement
                  </button>
                </div>
                <div className="space-y-2 max-h-40 overflow-y-auto">
                  {draftSupplies.map((s, idx) => (
                    <div key={idx} className="grid grid-cols-12 gap-2 items-center text-xs">
                      <select
                        value={s.location_name}
                        onChange={(e) => {
                          const next = [...draftSupplies];
                          next[idx].location_name = e.target.value;
                          setDraftSupplies(next);
                        }}
                        className="col-span-4 rounded border border-slate-300 px-2 py-1"
                      >
                        {draftLocations.length === 0 && <option value="Primary Zone">Primary Zone</option>}
                        {draftLocations.map((dl, i) => (
                          <option key={i} value={dl.name}>{dl.name}</option>
                        ))}
                      </select>
                      <select
                        value={s.item_id}
                        onChange={(e) => {
                          const next = [...draftSupplies];
                          next[idx].item_id = Number(e.target.value);
                          setDraftSupplies(next);
                        }}
                        className="col-span-4 rounded border border-slate-300 px-2 py-1"
                      >
                        {items.map((it) => (
                          <option key={it.id} value={it.id}>{it.name}</option>
                        ))}
                      </select>
                      <input
                        type="number"
                        min={1}
                        value={s.quantity_requested}
                        onChange={(e) => {
                          const next = [...draftSupplies];
                          next[idx].quantity_requested = Number(e.target.value);
                          setDraftSupplies(next);
                        }}
                        className="col-span-2 rounded border border-slate-300 px-2 py-1"
                      />
                      <select
                        value={s.urgency}
                        onChange={(e) => {
                          const next = [...draftSupplies];
                          next[idx].urgency = e.target.value as typeof s.urgency;
                          setDraftSupplies(next);
                        }}
                        className="col-span-2 rounded border border-slate-300 px-2 py-1"
                      >
                        <option value="critical">Crit</option>
                        <option value="high">High</option>
                        <option value="medium">Med</option>
                      </select>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Interactive Map Area Selector */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-50 p-2.5 rounded-lg border border-slate-200">
                <span className="text-xs font-semibold text-slate-700 flex items-center gap-1">
                  <MapPin className="w-3.5 h-3.5 text-blue-600" /> Map Click Mode:
                </span>
                <div className="flex gap-1.5">
                  {(["center", "location", "warehouse"] as const).map((m) => (
                    <button
                      type="button"
                      key={m}
                      onClick={() => setClickMode(m)}
                      className={`px-2.5 py-1 rounded text-xs font-medium capitalize ${
                        clickMode === m ? "bg-slate-900 text-white" : "bg-white border border-slate-300 text-slate-700"
                      }`}
                    >
                      {m === "center" ? "Set Epicenter" : m === "location" ? "Add Emergency Site" : "Add Warehouse"}
                    </button>
                  ))}
                </div>
              </div>

              {clickMode === "location" && (
                <div className="grid grid-cols-4 gap-2 text-xs bg-blue-50/60 p-2.5 rounded-lg border border-blue-200">
                  <input
                    value={newLocName}
                    onChange={(e) => setNewLocName(e.target.value)}
                    placeholder="Site Name (then click map)"
                    className="col-span-2 rounded border border-slate-300 px-2 py-1 bg-white"
                  />
                  <select
                    value={newLocType}
                    onChange={(e) => setNewLocType(e.target.value as typeof newLocType)}
                    className="rounded border border-slate-300 px-2 py-1 bg-white"
                  >
                    <option value="hospital">Hospital</option>
                    <option value="shelter">Shelter</option>
                    <option value="relief_camp">Relief Camp</option>
                    <option value="incident_zone">Incident</option>
                  </select>
                  <select
                    value={newLocAccess}
                    onChange={(e) => setNewLocAccess(e.target.value as typeof newLocAccess)}
                    className="rounded border border-slate-300 px-2 py-1 bg-white"
                  >
                    <option value="accessible">Accessible</option>
                    <option value="restricted">Restricted</option>
                    <option value="cut_off">Cut Off</option>
                  </select>
                </div>
              )}

              <LeafletMap
                center={[centerLat, centerLng]}
                zoom={8}
                heightClass="h-[290px]"
                disasterRadiusKm={radiusKm}
                disasterType={disasterType}
                locations={draftLocations as unknown as ScenarioLocation[]}
                warehouses={draftWarehouses.map((w, idx) => ({ id: idx + 1, ...w, status: "operational" }))}
                onMapClick={handleMapClick}
                selectedPin={pinCoords}
              />

              <div className="text-xs text-slate-600 flex flex-wrap gap-3">
                <span>Center: <b>{centerLat}, {centerLng}</b></span>
                <span>Locations added: <b>{draftLocations.length}</b></span>
                <span>Warehouses added: <b>{draftWarehouses.length}</b></span>
              </div>
            </div>
          </div>

          <div className="flex justify-end gap-3 pt-3 border-t border-slate-100">
            <button
              type="button"
              disabled={saving}
              onClick={() => submitScenario(false)}
              className="px-4 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-sm font-medium"
            >
              Save as Draft
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => submitScenario(true)}
              className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-sm font-medium flex items-center gap-2"
            >
              <Rocket className="w-4 h-4" /> Save &amp; Launch Scenario
            </button>
          </div>
        </div>
      )}

      {/* Existing Scenarios List */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {scenarios.map((s) => (
          <div
            key={s.id}
            className={`bg-white rounded-xl border p-5 shadow-sm transition-all ${
              s.id === activeScenarioId ? "border-blue-500 ring-2 ring-blue-100" : "border-slate-200"
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <SeverityBadge value={s.severity} />
                  <SeverityBadge value={s.status} />
                  <span className="text-xs font-semibold text-slate-500 uppercase">{s.disaster_type}</span>
                </div>
                <h3 className="text-base font-bold text-slate-900 mt-1.5">{s.name}</h3>
                <p className="text-xs text-slate-500">{s.region_name}</p>
              </div>
              <div className="flex gap-1.5">
                {s.status !== "active" && (
                  <button
                    onClick={() => launchScenario(s.id)}
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium flex items-center gap-1"
                  >
                    <Play className="w-3.5 h-3.5" /> Launch
                  </button>
                )}
                <button
                  onClick={() => onSelectScenario(s.id)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium ${
                    s.id === activeScenarioId
                      ? "bg-blue-600 text-white"
                      : "border border-slate-300 text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  {s.id === activeScenarioId ? "Selected" : "Select"}
                </button>
                {scenarios.length > 1 && (
                  <button
                    onClick={() => deleteScenario(s.id)}
                    className="p-1.5 rounded-lg border border-slate-200 text-slate-400 hover:text-red-600 hover:border-red-200"
                    title="Delete scenario"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>

            {s.description && <p className="text-xs text-slate-600 mt-3 leading-relaxed">{s.description}</p>}

            <div className="grid grid-cols-4 gap-2 mt-4 pt-3 border-t border-slate-100 text-center">
              <div>
                <div className="text-xs text-slate-400">Affected Pop</div>
                <div className="text-sm font-bold text-slate-800">{s.affected_population.toLocaleString()}</div>
              </div>
              <div>
                <div className="text-xs text-slate-400">Radius</div>
                <div className="text-sm font-bold text-slate-800">{s.radius_km} km</div>
              </div>
              <div>
                <div className="text-xs text-slate-400">Sites</div>
                <div className="text-sm font-bold text-slate-800">{s.location_count ?? 0}</div>
              </div>
              <div>
                <div className="text-xs text-slate-400">Requests</div>
                <div className="text-sm font-bold text-slate-800">{s.request_count ?? 0}</div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
