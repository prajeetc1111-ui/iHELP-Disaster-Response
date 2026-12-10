import React, { useEffect, useState } from "react";
import { Bot, KeyRound, Sparkles, X } from "lucide-react";
import { api } from "../lib/api";
import type { AIConfigData } from "../types";

interface AIDrawerProps {
  open: boolean;
  onClose: () => void;
  scenarioId: number;
}

export const AIDrawer: React.FC<AIDrawerProps> = ({ open, onClose, scenarioId }) => {
  const [tab, setTab] = useState<"advisor" | "config">("advisor");
  const [question, setQuestion] = useState(
    "Analyze current bottlenecks, unfulfilled critical demand, and weather route disruptions."
  );
  const [loading, setLoading] = useState(false);
  const [advice, setAdvice] = useState<{
    engine: string;
    context_snapshot: string;
    analysis: string;
    recommendations: string[];
  } | null>(null);

  const [cfg, setCfg] = useState<AIConfigData>({
    provider: "local_nlp",
    model_name: "gemini-2.0-flash",
    has_api_key: false,
    api_key_masked: "",
    temperature: 0.2,
    auto_classify_social: true,
    auto_route_advisory: true,
  });
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [savedMsg, setSavedMsg] = useState("");

  useEffect(() => {
    if (!open) return;
    api.get<AIConfigData>("/api/ai/config").then(setCfg).catch(() => {});
    runAnalysis();
  }, [open, scenarioId]);

  const runAnalysis = async () => {
    setLoading(true);
    try {
      const res = await api.post<typeof advice>("/api/ai/decision-support", {
        scenario_id: scenarioId,
        question,
      });
      setAdvice(res);
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  };

  const saveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavedMsg("");
    const updated = await api.put<AIConfigData>("/api/ai/config", {
      provider: cfg.provider,
      model_name: cfg.model_name,
      api_key: apiKeyInput ? apiKeyInput : undefined,
      temperature: cfg.temperature,
      auto_classify_social: cfg.auto_classify_social,
      auto_route_advisory: cfg.auto_route_advisory,
    });
    setCfg(updated);
    setApiKeyInput("");
    setSavedMsg("AI credentials & engine preferences saved.");
  };

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-xs">
      <div className="w-full max-w-lg bg-white h-full shadow-2xl border-l border-slate-200 flex flex-col">
        <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-950 text-white">
          <div className="flex items-center gap-2.5">
            <Sparkles className="w-5 h-5 text-sky-400" />
            <div>
              <h2 className="font-semibold text-sm">iHELP AI Decision Support & Credentials</h2>
              <p className="text-[11px] text-slate-400">
                Active Engine: {cfg.provider === "local_nlp" ? "Built-in Tactical AI + NLP" : `${cfg.provider.toUpperCase()} (${cfg.model_name})`}
              </p>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-300">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex border-b border-slate-200 px-5 pt-2 gap-4 text-sm font-medium">
          <button
            onClick={() => setTab("advisor")}
            className={`pb-2.5 border-b-2 transition-colors flex items-center gap-1.5 ${
              tab === "advisor" ? "border-blue-600 text-blue-600" : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <Bot className="w-4 h-4" /> Tactical Advisor
          </button>
          <button
            onClick={() => setTab("config")}
            className={`pb-2.5 border-b-2 transition-colors flex items-center gap-1.5 ${
              tab === "config" ? "border-blue-600 text-blue-600" : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            <KeyRound className="w-4 h-4" /> LLM API Configuration
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {tab === "advisor" ? (
            <>
              <div>
                <label className="block text-xs font-semibold text-slate-600 uppercase mb-1.5">
                  Ask Logistics AI Advisor
                </label>
                <textarea
                  rows={3}
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:ring-2 focus:ring-blue-500 focus:outline-none"
                />
                <button
                  onClick={runAnalysis}
                  disabled={loading}
                  className="mt-2 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium disabled:opacity-60"
                >
                  {loading ? "Analyzing Operational State..." : "Run AI Operational Assessment"}
                </button>
              </div>

              {advice && (
                <div className="space-y-3">
                  <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs text-slate-600">
                    <span className="font-semibold text-slate-800">Telemetry Snapshot:</span> {advice.context_snapshot}
                  </div>
                  <div className="p-4 rounded-xl bg-blue-50/70 border border-blue-200">
                    <div className="text-xs font-semibold text-blue-800 uppercase mb-1.5">
                      {advice.engine}
                    </div>
                    <p className="text-sm text-slate-800 whitespace-pre-line leading-relaxed">{advice.analysis}</p>
                  </div>
                  <div className="space-y-2">
                    <h4 className="text-xs font-semibold text-slate-600 uppercase">Actionable Priorities</h4>
                    {advice.recommendations.map((rec, i) => (
                      <div key={i} className="p-3 rounded-lg border border-slate-200 bg-white text-sm text-slate-700 flex gap-2.5">
                        <span className="w-5 h-5 rounded-full bg-blue-100 text-blue-700 text-xs font-bold flex items-center justify-center shrink-0">
                          {i + 1}
                        </span>
                        <span>{rec}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          ) : (
            <form onSubmit={saveConfig} className="space-y-4">
              <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800">
                Configure an external Gemini or OpenAI-compatible API key for generative reasoning, or use{" "}
                <b>Built-in Local NLP &amp; Tactical AI</b> offline with zero external credentials.
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">AI Provider</label>
                <select
                  value={cfg.provider}
                  onChange={(e) => setCfg({ ...cfg, provider: e.target.value as AIConfigData["provider"] })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="local_nlp">Built-in Local NLP &amp; Tactical AI (No Key Required)</option>
                  <option value="gemini">Google Gemini API</option>
                  <option value="openai">OpenAI / Compatible API</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Model Identifier</label>
                <input
                  type="text"
                  value={cfg.model_name}
                  onChange={(e) => setCfg({ ...cfg, model_name: e.target.value })}
                  placeholder="gemini-2.0-flash or gpt-4o-mini"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  API Key {cfg.has_api_key ? `(Saved: ${cfg.api_key_masked})` : "(Optional)"}
                </label>
                <input
                  type="password"
                  value={apiKeyInput}
                  onChange={(e) => setApiKeyInput(e.target.value)}
                  placeholder="Enter new API key or leave blank to keep existing"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={cfg.auto_classify_social}
                  onChange={(e) => setCfg({ ...cfg, auto_classify_social: e.target.checked })}
                />
                Enrich simulated social reports via configured LLM
              </label>
              <button
                type="submit"
                className="w-full py-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-sm font-medium"
              >
                Save AI Configuration
              </button>
              {savedMsg && <p className="text-xs text-emerald-700 font-medium">{savedMsg}</p>}
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
