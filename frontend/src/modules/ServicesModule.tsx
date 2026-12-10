import React, { useEffect, useState } from "react";
import { ClipboardList, HeartHandshake, Plus, Users } from "lucide-react";
import { api } from "../lib/api";
import type {
  PersonnelItem,
  ScenarioLocation,
  ServiceOpItem,
  SupplyItemMeta,
  VehicleItem,
} from "../types";
import { SeverityBadge } from "../components/SeverityBadge";

interface Props {
  scenarioId: number;
  refreshToken: number;
  onDataChanged: () => void;
}

export const ServicesModule: React.FC<Props> = ({ scenarioId, refreshToken, onDataChanged }) => {
  const [services, setServices] = useState<ServiceOpItem[]>([]);
  const [locations, setLocations] = useState<ScenarioLocation[]>([]);
  const [staff, setStaff] = useState<PersonnelItem[]>([]);
  const [vehicles, setVehicles] = useState<VehicleItem[]>([]);
  const [items, setItems] = useState<SupplyItemMeta[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [error, setError] = useState("");

  // Create form
  const [name, setName] = useState("");
  const [serviceType, setServiceType] = useState("search_and_rescue");
  const [locId, setLocId] = useState(0);
  const [priority, setPriority] = useState(4);
  const [targetBenef, setTargetBenef] = useState(2000);
  const [reqStaff, setReqStaff] = useState(5);
  const [selPersonIds, setSelPersonIds] = useState<number[]>([]);
  const [selVehicleIds, setSelVehicleIds] = useState<number[]>([]);
  const [supItemId, setSupItemId] = useState(0);
  const [supQty, setSupQty] = useState(50);

  const loadData = async () => {
    const [sv, l, p, v, it] = await Promise.all([
      api.get<ServiceOpItem[]>(`/api/services?scenario_id=${scenarioId}`),
      api.get<ScenarioLocation[]>(`/api/locations?scenario_id=${scenarioId}`),
      api.get<PersonnelItem[]>("/api/personnel"),
      api.get<VehicleItem[]>("/api/vehicles"),
      api.get<SupplyItemMeta[]>("/api/items"),
    ]);
    setServices(sv);
    setLocations(l);
    setStaff(p);
    setVehicles(v);
    setItems(it);
    if (l.length > 0 && !l.some((x) => x.id === locId)) setLocId(l[0].id);
    else if (l.length === 0) setLocId(0);
    if (it.length > 0 && !supItemId) setSupItemId(it[0].id);
  };

  useEffect(() => {
    loadData().catch(() => {});
  }, [scenarioId, refreshToken]);

  const createService = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (!locId) {
      setError("Please add an emergency location to this scenario before planning a field service.");
      return;
    }
    try {
      const item = items.find((i) => i.id === supItemId);
      await api.post("/api/services", {
        scenario_id: scenarioId,
        location_id: locId,
        service_type: serviceType,
        name: name.trim(),
        priority,
        target_beneficiaries: targetBenef,
        required_personnel_count: reqStaff,
        allocated_personnel_ids: selPersonIds,
        allocated_vehicle_ids: selVehicleIds,
        allocated_supplies: item ? [{ item_id: item.id, item_name: item.name, quantity: supQty }] : [],
      });
      setName("");
      setSelPersonIds([]);
      setSelVehicleIds([]);
      setShowCreate(false);
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to create service operation");
    }
  };

  const advanceServed = async (svc: ServiceOpItem) => {
    setError("");
    try {
      const nextServed = Math.min(svc.target_beneficiaries, svc.beneficiaries_served + Math.round(svc.target_beneficiaries * 0.2));
      await api.patch(`/api/services/${svc.id}`, {
        beneficiaries_served: nextServed,
        status: nextServed >= svc.target_beneficiaries ? "completed" : "active",
      });
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update progress");
    }
  };

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Humanitarian Field Service Planning</h2>
          <p className="text-xs text-slate-500">
            Coordinate Search &amp; Rescue, Evacuation, Food Distribution, Medical Assistance &amp; Shelter Management.
          </p>
        </div>
        <button
          onClick={() => setShowCreate((v) => !v)}
          className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5 self-start"
        >
          <Plus className="w-4 h-4" /> Plan New Field Service
        </button>
      </div>

      {error && <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{error}</div>}

      {showCreate && (
        <form onSubmit={createService} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <h3 className="text-sm font-bold text-slate-900">Create Service Operation</h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Operation Name</label>
              <input required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Morigaon Mobile Medical Camp" className="w-full rounded-lg border border-slate-300 px-3 py-2" />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Service Type</label>
              <select value={serviceType} onChange={(e) => setServiceType(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2">
                <option value="search_and_rescue">Search &amp; Rescue</option>
                <option value="evacuation">Evacuation</option>
                <option value="food_distribution">Food Distribution</option>
                <option value="medical_assistance">Medical Assistance</option>
                <option value="shelter_management">Shelter Management</option>
              </select>
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Target Location</label>
              <select value={locId} onChange={(e) => setLocId(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-3 py-2">
                {locations.map((l) => (
                  <option key={l.id} value={l.id}>{l.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Target Beneficiaries</label>
              <input type="number" min={10} value={targetBenef} onChange={(e) => setTargetBenef(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-3 py-2" />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Required Staff Count</label>
              <input type="number" min={1} value={reqStaff} onChange={(e) => setReqStaff(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-3 py-2" />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Priority (1-5)</label>
              <input type="number" min={1} max={5} value={priority} onChange={(e) => setPriority(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-3 py-2" />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Allocate Available Personnel</label>
              <div className="max-h-28 overflow-y-auto border border-slate-200 rounded-lg p-2 space-y-1">
                {staff.filter((p) => p.availability === "available").map((p) => (
                  <label key={p.id} className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={selPersonIds.includes(p.id)}
                      onChange={(e) =>
                        setSelPersonIds((prev) =>
                          e.target.checked ? [...prev, p.id] : prev.filter((x) => x !== p.id)
                        )
                      }
                    />
                    <span>{p.name} ({p.role})</span>
                  </label>
                ))}
              </div>
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Assign Equipment / Supplies &amp; Vehicles</label>
              <div className="flex gap-2 mb-2">
                <select value={supItemId} onChange={(e) => setSupItemId(Number(e.target.value))} className="flex-1 rounded border border-slate-300 px-2 py-1.5">
                  {items.map((it) => (
                    <option key={it.id} value={it.id}>{it.name}</option>
                  ))}
                </select>
                <input type="number" min={1} value={supQty} onChange={(e) => setSupQty(Number(e.target.value))} className="w-20 rounded border border-slate-300 px-2 py-1.5" />
              </div>
              <div className="max-h-20 overflow-y-auto border border-slate-200 rounded-lg p-2 space-y-1">
                {vehicles.filter((v) => v.status === "available").map((v) => (
                  <label key={v.id} className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={selVehicleIds.includes(v.id)}
                      onChange={(e) =>
                        setSelVehicleIds((prev) =>
                          e.target.checked ? [...prev, v.id] : prev.filter((x) => x !== v.id)
                        )
                      }
                    />
                    <span>{v.callsign} ({v.vehicle_type})</span>
                  </label>
                ))}
              </div>
            </div>
          </div>

          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setShowCreate(false)} className="px-3 py-1.5 text-xs text-slate-600">Cancel</button>
            <button type="submit" className="px-4 py-2 rounded-lg bg-slate-900 text-white text-xs font-semibold">Launch Service Operation</button>
          </div>
        </form>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {services.length === 0 ? (
          <div className="lg:col-span-2 bg-white rounded-xl border border-dashed border-slate-300 p-8 text-center text-xs text-slate-500">
            No field service operations planned for this scenario yet. Click &ldquo;Plan New Field Service&rdquo; above.
          </div>
        ) : services.map((s) => {
          const pct = Math.min(100, Math.round((s.beneficiaries_served / Math.max(1, s.target_beneficiaries)) * 100));
          return (
            <div key={s.id} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <SeverityBadge value={s.status} />
                    <span className="text-[11px] font-semibold uppercase text-blue-700 bg-blue-50 px-2 py-0.5 rounded">
                      {s.service_type.replace(/_/g, " ")}
                    </span>
                    <span className="text-[11px] font-mono text-slate-500">P{s.priority}</span>
                  </div>
                  <h3 className="text-base font-bold text-slate-900 mt-1.5">{s.name}</h3>
                  <p className="text-xs text-slate-500">{s.location_name}</p>
                </div>
                {s.status !== "completed" && (
                  <button
                    onClick={() => advanceServed(s)}
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold shrink-0"
                  >
                    +20% Progress
                  </button>
                )}
              </div>

              <div>
                <div className="flex justify-between text-xs mb-1">
                  <span className="text-slate-600 flex items-center gap-1">
                    <HeartHandshake className="w-3.5 h-3.5 text-rose-500" /> Beneficiaries Served
                  </span>
                  <span className="font-bold text-slate-900">
                    {s.beneficiaries_served.toLocaleString()} / {s.target_beneficiaries.toLocaleString()} ({pct}%)
                  </span>
                </div>
                <div className="w-full bg-slate-100 rounded-full h-2">
                  <div className="bg-emerald-500 h-2 rounded-full transition-all" style={{ width: `${pct}%` }} />
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2 pt-2 border-t border-slate-100 text-xs">
                <div>
                  <div className="text-[10px] text-slate-400 uppercase font-semibold flex items-center gap-1">
                    <Users className="w-3 h-3" /> Personnel
                  </div>
                  <div className="font-semibold text-slate-800 mt-0.5">
                    {s.allocated_personnel.length} / {s.required_personnel_count} assigned
                  </div>
                  <div className="text-[11px] text-slate-500 truncate">
                    {s.allocated_personnel.map((p) => p.name).join(", ") || "Pending auto-allocation"}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-400 uppercase font-semibold flex items-center gap-1">
                    <ClipboardList className="w-3 h-3" /> Supplies
                  </div>
                  <div className="text-[11px] text-slate-700 mt-0.5">
                    {s.allocated_supplies.length > 0
                      ? s.allocated_supplies.map((x, idx) => <div key={idx}>{x.quantity} &times; {x.item_name}</div>)
                      : "None earmarked"}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-400 uppercase font-semibold">Vehicles</div>
                  <div className="text-[11px] text-slate-700 mt-0.5">
                    {s.allocated_vehicles.map((v) => v.callsign).join(", ") || "None"}
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
