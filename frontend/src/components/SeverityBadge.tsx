import React from "react";

const STYLE_MAP: Record<string, string> = {
  critical: "bg-red-100 text-red-800 border-red-200",
  extreme: "bg-red-100 text-red-800 border-red-200",
  blocked: "bg-red-100 text-red-800 border-red-200",
  cut_off: "bg-red-100 text-red-800 border-red-200",
  delayed: "bg-amber-100 text-amber-800 border-amber-200",
  flooded: "bg-amber-100 text-amber-800 border-amber-200",
  high: "bg-orange-100 text-orange-800 border-orange-200",
  restricted: "bg-orange-100 text-orange-800 border-orange-200",
  warning: "bg-amber-100 text-amber-800 border-amber-200",
  congested: "bg-amber-100 text-amber-800 border-amber-200",
  moderate: "bg-yellow-100 text-yellow-800 border-yellow-200",
  medium: "bg-yellow-100 text-yellow-800 border-yellow-200",
  pending: "bg-slate-100 text-slate-700 border-slate-200",
  draft: "bg-slate-100 text-slate-700 border-slate-200",
  unverified: "bg-amber-50 text-amber-700 border-amber-200",
  active: "bg-blue-100 text-blue-800 border-blue-200",
  in_transit: "bg-sky-100 text-sky-800 border-sky-200",
  allocated: "bg-indigo-100 text-indigo-800 border-indigo-200",
  deployed: "bg-indigo-100 text-indigo-800 border-indigo-200",
  assigned: "bg-indigo-100 text-indigo-800 border-indigo-200",
  operational: "bg-emerald-100 text-emerald-800 border-emerald-200",
  available: "bg-emerald-100 text-emerald-800 border-emerald-200",
  accessible: "bg-emerald-100 text-emerald-800 border-emerald-200",
  open: "bg-emerald-100 text-emerald-800 border-emerald-200",
  delivered: "bg-emerald-100 text-emerald-800 border-emerald-200",
  fulfilled: "bg-emerald-100 text-emerald-800 border-emerald-200",
  verified: "bg-emerald-100 text-emerald-800 border-emerald-200",
  completed: "bg-emerald-100 text-emerald-800 border-emerald-200",
  low: "bg-slate-100 text-slate-700 border-slate-200",
  info: "bg-sky-100 text-sky-800 border-sky-200",
  dismissed: "bg-slate-100 text-slate-500 border-slate-200",
  awaiting_approval: "bg-amber-100 text-amber-900 border-amber-300",
  approved_dispatched: "bg-emerald-100 text-emerald-800 border-emerald-200",
  approved: "bg-emerald-100 text-emerald-800 border-emerald-200",
  rejected: "bg-red-100 text-red-800 border-red-200",
  failed: "bg-red-100 text-red-800 border-red-200",
  timed_out: "bg-red-100 text-red-800 border-red-200",
  retried: "bg-amber-100 text-amber-800 border-amber-200",
  running: "bg-sky-100 text-sky-800 border-sky-200",
};

export const SeverityBadge: React.FC<{ value: string; className?: string }> = ({
  value,
  className = "",
}) => {
  const key = (value || "low").toLowerCase();
  const style = STYLE_MAP[key] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold uppercase tracking-wide border ${style} ${className}`}
    >
      {value.replace(/_/g, " ")}
    </span>
  );
};
