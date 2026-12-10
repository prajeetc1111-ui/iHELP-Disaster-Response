import React, { useEffect, useState } from "react";
import { CheckCircle2, ImagePlus, MessageSquareWarning, PlusCircle, ShieldCheck, XCircle } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import type { DisasterScenario, SocialReport } from "../types";
import { LeafletMap } from "../components/LeafletMap";
import { SeverityBadge } from "../components/SeverityBadge";

interface Props {
  scenarioId: number;
  refreshToken: number;
  onDataChanged: () => void;
}

const SAMPLE_POSTS = [
  {
    handle: "@morigaon_ward4",
    text: "URGENT: Water level rising rapidly near Morigaon District Civil Hospital. 60 patients stranded, need clean drinking water, insulin medicine, and rescue boats!",
    img: "flooded_hospital_entrance.jpg",
  },
  {
    handle: "@kampur_citizen",
    text: "Building collapse reported beside Kampur Town Flood Shelter after embankment breach. Injuries reported, need trauma medical kits and tents.",
    img: "collapsed_structure_debris.jpg",
  },
  {
    handle: "@raha_volunteer",
    text: "Transformer fire near Raha Junction Staging Camp! Families need food rations and evacuation vans.",
    img: "fire_smoke_substation.jpg",
  },
];

export const SocialMediaModule: React.FC<Props> = ({ scenarioId, refreshToken, onDataChanged }) => {
  const [verified, setVerified] = useState<SocialReport[]>([]);
  const [unverified, setUnverified] = useState<SocialReport[]>([]);
  const [disclaimer, setDisclaimer] = useState("");
  const [agg, setAgg] = useState<{
    by_category: { category: string; count: number }[];
    by_need: { need: string; count: number }[];
    total: number;
    duplicates_detected: number;
  }>({ by_category: [], by_need: [], total: 0, duplicates_detected: 0 });
  const [scenario, setScenario] = useState<DisasterScenario | null>(null);

  // Submission state
  const [authorHandle, setAuthorHandle] = useState("@citizen_field_reporter");
  const [rawText, setRawText] = useState("");
  const [imageLabel, setImageLabel] = useState("");
  const [imageBase64, setImageBase64] = useState<string | undefined>(undefined);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const loadData = async () => {
    const [soc, scs] = await Promise.all([
      api.get<{
        disclaimer: string;
        verified: SocialReport[];
        unverified: SocialReport[];
        aggregation: typeof agg;
      }>(`/api/social?scenario_id=${scenarioId}`),
      api.get<DisasterScenario[]>("/api/scenarios"),
    ]);
    setDisclaimer(soc.disclaimer);
    setVerified(soc.verified);
    setUnverified(soc.unverified);
    setAgg(soc.aggregation);
    setScenario(scs.find((s) => s.id === scenarioId) || scs[0] || null);
  };

  useEffect(() => {
    loadData().catch(() => {});
  }, [scenarioId, refreshToken]);

  const handleImageUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setImageLabel(file.name);
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") setImageBase64(reader.result);
    };
    reader.readAsDataURL(file);
  };

  const submitPost = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (rawText.trim().length < 5) {
      setError("Emergency report text must be at least 5 characters.");
      return;
    }
    setSubmitting(true);
    try {
      await api.post("/api/social/submit", {
        scenario_id: scenarioId,
        platform: "Simulated Citizen Feed",
        author_handle: authorHandle,
        raw_text: rawText,
        image_label: imageLabel || undefined,
        image_base64: imageBase64,
      });
      setRawText("");
      setImageLabel("");
      setImageBase64(undefined);
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to classify social report");
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerify = async (id: number, status: "verified" | "dismissed", createReq: boolean) => {
    setError("");
    try {
      await api.post(`/api/social/${id}/verify`, {
        verification_status: status,
        create_emergency_request: createReq,
        quantity_requested: 100,
      });
      await loadData();
      onDataChanged();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to verify report");
    }
  };

  return (
    <div className="space-y-6">
      {/* Simulation Disclaimer */}
      <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 flex items-start gap-3 text-xs text-amber-900">
        <MessageSquareWarning className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
        <div>
          <span className="font-bold">Simulated Emergency Intelligence Feed:</span>{" "}
          {disclaimer ||
            "Posts displayed and analyzed in this module are simulated operational test feeds for NLP & image classification triage, not live external social media streams."}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">{error}</div>
      )}

      {/* Submit + Map + Aggregation */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
        {/* Submit Simulated Post Form */}
        <form onSubmit={submitPost} className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
          <h3 className="text-sm font-bold text-slate-900">Submit Simulated Post &amp; Image for NLP/CV Triage</h3>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Load Sample Feed Post</label>
            <div className="flex flex-wrap gap-1.5">
              {SAMPLE_POSTS.map((sp, i) => (
                <button
                  type="button"
                  key={i}
                  onClick={() => {
                    setAuthorHandle(sp.handle);
                    setRawText(sp.text);
                    setImageLabel(sp.img);
                  }}
                  className="text-[11px] px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium"
                >
                  Sample #{i + 1}
                </button>
              ))}
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Reporter Handle</label>
            <input
              value={authorHandle}
              onChange={(e) => setAuthorHandle(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Emergency Report Text</label>
            <textarea
              rows={3}
              required
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
              placeholder="Describe incident, location, and needed food/water/medicine..."
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
          </div>
          <div className="flex items-center justify-between gap-2">
            <label className="flex items-center gap-1.5 text-xs text-slate-700 cursor-pointer px-3 py-1.5 rounded-lg border border-slate-300 bg-slate-50 hover:bg-slate-100">
              <ImagePlus className="w-4 h-4 text-blue-600" />
              <span>{imageLabel ? imageLabel.slice(0, 22) : "Attach Disaster Image"}</span>
              <input type="file" accept="image/*" onChange={handleImageUpload} className="hidden" />
            </label>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold disabled:opacity-60"
            >
              {submitting ? "Classifying..." : "Analyze & Classify"}
            </button>
          </div>
        </form>

        {/* Extracted Reports Map */}
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <h3 className="text-sm font-bold text-slate-900 mb-2">Geolocated Social Reports Map</h3>
          <LeafletMap
            center={[scenario?.center_lat ?? 26.22, scenario?.center_lng ?? 92.25]}
            zoom={9}
            heightClass="h-[260px]"
            socialReports={[...verified, ...unverified]}
          />
        </div>

        {/* Incident Aggregation Chart */}
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-sm font-bold text-slate-900">Incident Aggregation</h3>
            <span className="text-xs text-slate-500">
              Total: {agg.total} • Duplicates: {agg.duplicates_detected}
            </span>
          </div>
          <div className="h-[250px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={agg.by_category}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="category" tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" name="Incidents" fill="#f97316" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Verified vs Unverified Reports Split */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Unverified Queue */}
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900">Unverified Reports Queue ({unverified.length})</h3>
            <SeverityBadge value="unverified" />
          </div>
          <div className="space-y-3 max-h-[420px] overflow-y-auto pr-1">
            {unverified.map((r) => (
              <div key={r.id} className="p-3.5 rounded-lg border border-amber-200 bg-amber-50/30 space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-slate-900">{r.author_handle}</span>
                  <div className="flex items-center gap-1.5">
                    <SeverityBadge value={r.incident_category} />
                    <span className="px-2 py-0.5 rounded bg-slate-100 font-mono">
                      Credibility {(r.credibility_score * 100).toFixed(0)}%
                    </span>
                  </div>
                </div>
                <p className="text-slate-700 leading-relaxed">{r.raw_text}</p>
                <div className="flex flex-wrap gap-2 text-[11px] text-slate-600">
                  <span>Location: <b>{r.extracted_location_name}</b></span>
                  <span>Needs: <b>{r.detected_needs.join(", ")}</b></span>
                  {r.image_classification && (
                    <span className="text-blue-700">CV: {r.image_classification} ({Math.round((r.image_confidence || 0) * 100)}%)</span>
                  )}
                  {r.duplicate_of_id && (
                    <span className="text-red-600 font-semibold">Possible Duplicate of #{r.duplicate_of_id}</span>
                  )}
                </div>
                <div className="flex gap-2 pt-1">
                  <button
                    onClick={() => handleVerify(r.id, "verified", true)}
                    className="px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-700 text-white font-semibold flex items-center gap-1"
                  >
                    <PlusCircle className="w-3.5 h-3.5" /> Verify &amp; Create Request
                  </button>
                  <button
                    onClick={() => handleVerify(r.id, "verified", false)}
                    className="px-2.5 py-1 rounded border border-emerald-600 text-emerald-700 hover:bg-emerald-50 font-semibold flex items-center gap-1"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" /> Verify Only
                  </button>
                  <button
                    onClick={() => handleVerify(r.id, "dismissed", false)}
                    className="px-2.5 py-1 rounded border border-slate-300 text-slate-600 hover:bg-slate-100 flex items-center gap-1"
                  >
                    <XCircle className="w-3.5 h-3.5" /> Dismiss
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Verified Intelligence */}
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-emerald-600" /> Verified Emergency Reports ({verified.length})
            </h3>
            <SeverityBadge value="verified" />
          </div>
          <div className="space-y-3 max-h-[420px] overflow-y-auto pr-1">
            {verified.map((r) => (
              <div key={r.id} className="p-3.5 rounded-lg border border-emerald-200 bg-emerald-50/30 space-y-1.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-900">{r.author_handle}</span>
                  <div className="flex items-center gap-1.5">
                    <SeverityBadge value={r.incident_category} />
                    <span className="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 font-semibold">
                      Urgency {(r.urgency_score * 100).toFixed(0)}%
                    </span>
                  </div>
                </div>
                <p className="text-slate-700">{r.raw_text}</p>
                <div className="flex flex-wrap gap-3 text-[11px] text-slate-600">
                  <span>Location: <b>{r.extracted_location_name}</b></span>
                  <span>Needs: <b>{r.detected_needs.join(", ")}</b></span>
                  {r.image_classification && <span className="text-blue-700">CV: {r.image_classification}</span>}
                  {r.linked_request_id && (
                    <span className="text-emerald-700 font-semibold">Linked Demand Request #{r.linked_request_id}</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
