import React from 'react';
import { Gauge, Info } from 'lucide-react';
import type { AssumptionMeter, BQSBreakdown } from '../types/briefready';

export const AssumptionMeterCard: React.FC<{ meter: AssumptionMeter | null }> = ({ meter }) => {
  if (!meter) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-5 text-sm text-slate-500">
        Assumption Meter will compute once project requirements are analyzed or validated.
      </div>
    );
  }
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Gauge className="w-4 h-4 text-teal-700" />
          <h3 className="text-sm font-semibold text-slate-900">Assumption Meter</h3>
        </div>
        <span className="text-xs font-semibold px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200">
          {meter.unconfirmed_percentage}% To Be Confirmed
        </span>
      </div>
      <div className="w-full h-3 bg-slate-100 rounded-full overflow-hidden flex border border-slate-200">
        <div
          className="bg-teal-600 h-full transition-all"
          style={{ width: `${meter.confirmed_percentage}%` }}
          title={`Confirmed & Approved: ${meter.confirmed_percentage}%`}
        />
        <div
          className="bg-amber-400 h-full transition-all"
          style={{ width: `${meter.unconfirmed_percentage}%` }}
          title={`To Be Confirmed: ${meter.unconfirmed_percentage}%`}
        />
      </div>
      <div className="flex items-center justify-between text-xs text-slate-600">
        <span>
          Confirmed &amp; Approved: <strong>{meter.confirmed_percentage}%</strong>
        </span>
        <span>
          Unresolved: <strong>{meter.unresolved_count}</strong> / {meter.total_count}
        </span>
      </div>
      {meter.high_blocking_unresolved.length > 0 && (
        <div className="text-xs text-slate-600 pt-1 border-t border-slate-100">
          Highest-blocking unresolved IDs:{' '}
          <span className="font-mono font-semibold text-slate-800">
            {meter.high_blocking_unresolved.join(', ')}
          </span>
        </div>
      )}
    </div>
  );
};

export const BqsPanelCard: React.FC<{ bqs: BQSBreakdown | null }> = ({ bqs }) => {
  if (!bqs) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-5 text-sm text-slate-500">
        Brief Quality Score (BQS) will compute deterministically from the backend.
      </div>
    );
  }
  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-900">
          Brief Quality Score (Deterministic BQS)
        </h3>
        <span className="text-lg font-bold text-blue-700">{bqs.total_score} / 100</span>
      </div>
      <div className="space-y-2">
        {bqs.components.map((comp) => (
          <div key={comp.name} className="space-y-1">
            <div className="flex justify-between text-xs">
              <span className="font-medium text-slate-700">
                {comp.name} ({Math.round(comp.weight * 100)}%)
              </span>
              <span className="text-slate-600">
                {comp.weighted_points.toFixed(1)} pts — {comp.detail}
              </span>
            </div>
            <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
              <div
                className="bg-blue-700 h-full rounded-full"
                style={{ width: `${comp.raw_score}%` }}
              />
            </div>
          </div>
        ))}
      </div>
      <div className="flex items-start gap-2 text-xs text-slate-600 bg-slate-50 border border-slate-200 rounded-lg p-2.5">
        <Info className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
        <span>{bqs.guardrail_note}</span>
      </div>
    </div>
  );
};
