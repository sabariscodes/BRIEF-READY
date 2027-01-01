import React from 'react';
import { AlertTriangle, BarChart3, Gauge, Info } from 'lucide-react';
import type { AssumptionMeter, BQSBreakdown } from '../types/briefready';

export const AssumptionMeterCard: React.FC<{ meter: AssumptionMeter | null }> = ({ meter }) => {
  if (!meter) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-5 text-sm text-slate-500 shadow-sm">
        Assumption Meter will compute once project requirements are analyzed or validated.
      </div>
    );
  }
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-teal-50 border border-teal-100">
            <Gauge className="w-4 h-4 text-teal-700" />
          </span>
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-slate-900">Assumption Meter</h3>
            <p className="text-xs text-slate-500">Confirmed scope vs. unresolved assumptions</p>
          </div>
        </div>
        <span className="shrink-0 whitespace-nowrap rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-800">
          {meter.unconfirmed_percentage}% To Be Confirmed
        </span>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div className="rounded-lg border border-teal-100 bg-teal-50/60 px-3 py-2.5">
          <div className="text-2xl font-bold leading-none tracking-tight text-teal-700 tabular-nums">
            {meter.confirmed_percentage}%
          </div>
          <div className="mt-1.5 text-[11px] font-semibold uppercase tracking-wide text-teal-800">
            Confirmed &amp; Approved
          </div>
        </div>
        <div className="rounded-lg border border-amber-100 bg-amber-50/60 px-3 py-2.5">
          <div className="text-2xl font-bold leading-none tracking-tight text-amber-700 tabular-nums">
            {meter.unresolved_count}
            <span className="text-sm font-semibold text-amber-700/70"> / {meter.total_count}</span>
          </div>
          <div className="mt-1.5 text-[11px] font-semibold uppercase tracking-wide text-amber-800">
            Unresolved
          </div>
        </div>
      </div>

      <div className="space-y-2">
        <div className="flex h-2.5 w-full overflow-hidden rounded-full border border-slate-200 bg-slate-100">
          <div
            className="h-full bg-teal-600 transition-all"
            style={{ width: `${meter.confirmed_percentage}%` }}
            title={`Confirmed & Approved: ${meter.confirmed_percentage}%`}
          />
          <div
            className="h-full bg-amber-400 transition-all"
            style={{ width: `${meter.unconfirmed_percentage}%` }}
            title={`To Be Confirmed: ${meter.unconfirmed_percentage}%`}
          />
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-teal-600" aria-hidden="true" />
            Confirmed &amp; Approved
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-amber-400" aria-hidden="true" />
            To Be Confirmed
          </span>
        </div>
      </div>

      {meter.high_blocking_unresolved.length > 0 && (
        <div className="space-y-2 border-t border-slate-100 pt-3">
          <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
            Highest-blocking unresolved IDs
          </div>
          <div className="flex flex-wrap gap-1.5">
            {meter.high_blocking_unresolved.map((reqId, index) => (
              <span
                key={`${reqId}-${index}`}
                className="inline-flex items-center rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 font-mono text-[11px] font-semibold text-amber-800"
              >
                {reqId}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};

export const BqsPanelCard: React.FC<{ bqs: BQSBreakdown | null }> = ({ bqs }) => {
  if (!bqs) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-5 text-sm text-slate-500 shadow-sm">
        Brief Quality Score (BQS) will compute deterministically from the backend.
      </div>
    );
  }
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-50 border border-blue-100">
            <BarChart3 className="w-4 h-4 text-blue-700" />
          </span>
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-slate-900">Brief Quality Score</h3>
            <p className="text-xs text-slate-500">Deterministic BQS</p>
          </div>
        </div>
        <span className="shrink-0 whitespace-nowrap text-2xl font-bold tracking-tight text-blue-700 tabular-nums">
          {bqs.total_score} / 100
        </span>
      </div>

      <div className="space-y-3">
        {bqs.components.map((comp) => (
          <div key={comp.name} className="space-y-1.5">
            <div className="flex items-baseline justify-between gap-3">
              <span className="min-w-0 truncate text-xs font-medium text-slate-800">
                {comp.name} ({Math.round(comp.weight * 100)}%)
              </span>
              <span className="shrink-0 text-xs font-semibold text-slate-700 tabular-nums">
                {comp.weighted_points.toFixed(1)} pts
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-blue-600 transition-all"
                style={{ width: `${comp.raw_score}%` }}
              />
            </div>
            <div className="text-[11px] text-slate-500">{comp.detail}</div>
          </div>
        ))}
      </div>

      <div className="flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
        <Info className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
        <span>{bqs.guardrail_note}</span>
      </div>
    </div>
  );
};
