import React, { useEffect, useState } from "react";
import { UserCheck, UserPlus, Wand2 } from "lucide-react";
import { api } from "../lib/api";
import type { OrganisationItem, PersonnelItem, ScenarioLocation } from "../types";
import { SeverityBadge } from "../components/SeverityBadge";

interface Props {
  scenarioId: number;
  refreshToken: number;
  onDataChanged: () => void;
}

const ROLES = [
  "all",
  "doctor",
  "nurse",
  "firefighter",
  "rescue_worker",
  "volunteer",
  "driver",
  "logistics_officer",
];

export const PersonnelModule: React.FC<Props> = ({ scenarioId, refreshToken, onDataChanged }) => {
  const [staff, setStaff] = useState<PersonnelItem[]>([]);
  const [orgs, setOrgs] = useState<OrganisationItem[]>([]);
  const [locations, setLocations] = useState<ScenarioLocation[]>([]);
  const [roleFilter, setRoleFilter] = useState("all");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [showAdd, setShowAdd] = useState(false);

  // New personnel form
  const [name, setName] = useState("");
  const [role, setRole] = useState("doctor");
  const [orgId, setOrgId] = useState(1);
  const [qualification, setQualification] = useState("");
  const [skillsText, setSkillsText] = useState("triage, emergency_care");
  const [transportReq, setTransportReq] = useState("4x4_van");

  const loadData = async () => {
    const [p, o, l] = await Promise.all([
      api.get<PersonnelItem[]>("/api/personnel"),
      api.get<OrganisationItem[]>("/api/organisations"),
      api.get<ScenarioLocation[]>(`/api/locations?scenario_id=${scenarioId}`),
    ]);
    setStaff(p);
    setOrgs(o);
    setLocations(l);
    if (o.length > 0 && orgId === 1) setOrgId(o[0].id);
  };

  useEffect(() => {
    loadData().catch(() => {});
  }, [scenarioId, refreshToken]);

  const autoAllocate = async () => {
    setError("");
    try {
      const res = await api.post<{ allocated_count: number }>("/api/personnel/auto-allocate", {
        scenario_id: scenarioId,
      });
      setNotice(`Skill & priority allocator deployed ${res.allocated_count} available responder(s) to field operations.`);
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Auto-allocation failed");
    }
  };

  const assignToLocation = async (person: PersonnelItem, locationId: number) => {
    setError("");
    const loc = locations.find((l) => l.id === locationId);
    if (!loc) return;
    try {
      await api.patch(`/api/personnel/${person.id}/assign`, {
        availability: "deployed",
        current_assignment: `Assigned to ${loc.name}`,
        assigned_location_id: locationId,
      });
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Assignment failed");
    }
  };

  const releasePerson = async (personId: number) => {
    setError("");
    try {
      await api.patch(`/api/personnel/${personId}/assign`, {
        availability: "available",
        current_assignment: null,
        assigned_location_id: null,
        assigned_service_id: null,
      });
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to release responder");
    }
  };

  const createPersonnel = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (name.trim().length < 2 || qualification.trim().length < 2) {
      setError("Name and qualification must be at least 2 characters.");
      return;
    }
    try {
      await api.post("/api/personnel", {
        organisation_id: orgId,
        scenario_id: scenarioId,
        name: name.trim(),
        role,
        qualification: qualification.trim(),
        skills: skillsText.split(",").map((s) => s.trim()).filter(Boolean),
        availability: "available",
        transport_required: transportReq,
      });
      setName("");
      setQualification("");
      setShowAdd(false);
      setNotice("Responder registered.");
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to register personnel");
    }
  };

  const filtered = roleFilter === "all" ? staff : staff.filter((p) => p.role === roleFilter);

  return (
    <div className="space-y-5">
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Humanitarian Personnel &amp; Responder Allocation</h2>
          <p className="text-xs text-slate-500">
            Doctors, nurses, firefighters, rescue workers, volunteers, drivers &amp; logistics officers.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={autoAllocate}
            className="px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5"
          >
            <Wand2 className="w-4 h-4" /> Skill-Based Auto-Allocate
          </button>
          <button
            onClick={() => setShowAdd((v) => !v)}
            className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold flex items-center gap-1.5"
          >
            <UserPlus className="w-4 h-4" /> Register Personnel
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{error}</div>
      )}
      {notice && (
        <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 font-medium">{notice}</div>
      )}

      {showAdd && (
        <form onSubmit={createPersonnel} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm grid grid-cols-1 sm:grid-cols-6 gap-3 items-end">
          <div className="sm:col-span-2">
            <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
            <input value={name} onChange={(e) => setName(e.target.value)} required className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Role</label>
            <select value={role} onChange={(e) => setRole(e.target.value)} className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs">
              {ROLES.filter((r) => r !== "all").map((r) => (
                <option key={r} value={r}>{r.replace("_", " ")}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Organisation</label>
            <select value={orgId} onChange={(e) => setOrgId(Number(e.target.value))} className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs">
              {orgs.map((o) => (
                <option key={o.id} value={o.id}>{o.short_code}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Qualification</label>
            <input value={qualification} onChange={(e) => setQualification(e.target.value)} required placeholder="e.g., MD Trauma" className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs" />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Transport Need</label>
            <select value={transportReq} onChange={(e) => setTransportReq(e.target.value)} className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs">
              <option value="none">None</option>
              <option value="4x4_van">4x4 Van</option>
              <option value="rescue_boat">Rescue Boat</option>
              <option value="helicopter">Helicopter</option>
            </select>
          </div>
          <div className="sm:col-span-4">
            <label className="block text-xs font-semibold text-slate-700 mb-1">Skills (comma separated)</label>
            <input value={skillsText} onChange={(e) => setSkillsText(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs" />
          </div>
          <div className="sm:col-span-2 flex justify-end gap-2">
            <button type="button" onClick={() => setShowAdd(false)} className="px-3 py-1.5 text-xs text-slate-600">Cancel</button>
            <button type="submit" className="px-4 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-semibold">Save Responder</button>
          </div>
        </form>
      )}

      {/* Role Filter Pills */}
      <div className="flex flex-wrap gap-1.5">
        {ROLES.map((r) => (
          <button
            key={r}
            onClick={() => setRoleFilter(r)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize ${
              roleFilter === r ? "bg-slate-900 text-white" : "bg-white border border-slate-200 text-slate-700 hover:bg-slate-50"
            }`}
          >
            {r.replace("_", " ")} ({r === "all" ? staff.length : staff.filter((p) => p.role === r).length})
          </button>
        ))}
      </div>

      {/* Personnel Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="py-2.5 px-3">Name &amp; Org</th>
                <th className="py-2.5 px-3">Role &amp; Qualification</th>
                <th className="py-2.5 px-3">Skills</th>
                <th className="py-2.5 px-3">Availability</th>
                <th className="py-2.5 px-3">Assignment / Location</th>
                <th className="py-2.5 px-3">Transport Req</th>
                <th className="py-2.5 px-3">Deploy / Release</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((p) => (
                <tr key={p.id} className="hover:bg-slate-50">
                  <td className="py-2.5 px-3">
                    <div className="font-bold text-slate-900">{p.name}</div>
                    <div className="text-[11px] text-slate-500">{p.organisation_code} • {p.phone}</div>
                  </td>
                  <td className="py-2.5 px-3">
                    <div className="font-semibold capitalize text-slate-800">{p.role.replace("_", " ")}</div>
                    <div className="text-[11px] text-slate-500">{p.qualification}</div>
                  </td>
                  <td className="py-2.5 px-3">
                    <div className="flex flex-wrap gap-1 max-w-[200px]">
                      {p.skills.map((sk) => (
                        <span key={sk} className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 text-[10px]">
                          {sk}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="py-2.5 px-3"><SeverityBadge value={p.availability} /></td>
                  <td className="py-2.5 px-3">
                    <div className="font-medium text-slate-800">{p.current_assignment || "Standby"}</div>
                    <div className="text-[11px] text-slate-500">{p.location_name}</div>
                  </td>
                  <td className="py-2.5 px-3 capitalize">{p.transport_required.replace("_", " ")}</td>
                  <td className="py-2.5 px-3">
                    {p.availability === "available" ? (
                      <select
                        defaultValue=""
                        onChange={(e) => {
                          if (e.target.value) assignToLocation(p, Number(e.target.value));
                        }}
                        className="rounded border border-slate-300 px-2 py-1 text-[11px] bg-white"
                      >
                        <option value="">Deploy to site...</option>
                        {locations.map((l) => (
                          <option key={l.id} value={l.id}>{l.name}</option>
                        ))}
                      </select>
                    ) : (
                      <button
                        onClick={() => releasePerson(p.id)}
                        className="px-2.5 py-1 rounded border border-slate-300 hover:bg-slate-100 text-slate-700 font-medium flex items-center gap-1"
                      >
                        <UserCheck className="w-3 h-3" /> Release
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
