import React, { useEffect, useState } from 'react';
import { History, Loader2 } from 'lucide-react';
import { extractApiError, fetchApprovedBrief } from '../api/client';
import { useProjectStore } from '../context/ProjectContext';
import {
  ApprovalStatusBadge,
  EmptyProjectBanner,
  ErrorAlert,
  RequirementStateBadge,
} from '../components/StatusBadges';
import type { BriefResponse } from '../types/briefready';

export const ReplayPage: React.FC = () => {
  const { activeProject, loadSeedDemo } = useProjectStore();
  const [selectedVer, setSelectedVer] = useState<number | null>(null);
  const [replayData, setReplayData] = useState<BriefResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);

  const snapshots = activeProject?.snapshots ?? [];
  const activeVer =
    selectedVer && snapshots.some((s) => s.version === selectedVer)
      ? selectedVer
      : snapshots[snapshots.length - 1]?.version ?? null;

  useEffect(() => {
    if (!activeProject || activeVer === null) {
      setReplayData(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchApprovedBrief({
      project_context: activeProject,
      snapshot_version: activeVer,
    })
      .then((res) => {
        if (!cancelled) setReplayData(res);
      })
      .catch((err) => {
        if (!cancelled) setError(extractApiError(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activeProject, activeVer]);

  if (!activeProject) {
    return <EmptyProjectBanner onLoadDemo={loadSeedDemo} />;
  }

  const snap = snapshots.find((s) => s.version === activeVer) || null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">
          Decision Replay (Append-Only Version History)
        </h1>
        <p className="text-sm text-slate-600">
          Inspect historical project snapshots, approved scope, BQS, and Assumption Meter at any
          prior decision point.
        </p>
      </div>

      <ErrorAlert error={error} />

      {snapshots.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center text-sm text-slate-600">
          No historical snapshots saved yet. Snapshots are created on extraction, human decisions,
          and Scope Diff merges.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="bg-white border border-slate-200 rounded-xl p-4 space-y-2">
            <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2 mb-2">
              <History className="w-4 h-4 text-blue-700" />
              <span>Snapshot Timeline ({snapshots.length})</span>
            </h3>
            {[...snapshots].reverse().map((s) => (
              <button
                key={s.version}
                type="button"
                onClick={() => setSelectedVer(s.version)}
                className={`w-full text-left rounded-lg border p-3 transition-colors ${
                  s.version === activeVer
                    ? 'border-blue-700 bg-blue-50'
                    : 'border-slate-200 hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between text-xs font-bold">
                  <span className="font-mono text-slate-900">Version v{s.version}</span>
                  <span className="text-blue-700">BQS {s.bqs_score}</span>
                </div>
                <div className="text-xs font-medium text-slate-700 mt-1">{s.trigger_action}</div>
                <div className="text-[11px] text-slate-500 mt-0.5">{s.summary}</div>
              </button>
            ))}
          </div>

          <div className="lg:col-span-2 space-y-4">
            {loading && (
              <div className="bg-white border border-slate-200 rounded-xl p-6 flex items-center gap-2 text-sm text-slate-600">
                <Loader2 className="w-4 h-4 animate-spin" /> Loading historical snapshot...
              </div>
            )}

            {snap && replayData && (
              <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
                  <div>
                    <h3 className="text-lg font-bold text-slate-900">
                      Snapshot State at v{replayData.replay_version}
                    </h3>
                    <p className="text-xs text-slate-500">
                      Recorded {new Date(snap.timestamp).toLocaleString()} • {snap.summary}
                    </p>
                  </div>
                  <div className="flex gap-2 text-xs font-semibold">
                    <span className="px-2.5 py-1 rounded bg-blue-50 text-blue-800 border border-blue-200">
                      BQS: {replayData.bqs.total_score}/100
                    </span>
                    <span className="px-2.5 py-1 rounded bg-amber-50 text-amber-800 border border-amber-200">
                      Unconfirmed: {replayData.assumption_meter.unconfirmed_percentage}%
                    </span>
                  </div>
                </div>

                <div className="space-y-2">
                  <div className="text-xs font-semibold uppercase text-slate-500">
                    Requirements in v{snap.version} ({snap.requirements.length})
                  </div>
                  {snap.requirements.map((r) => (
                    <div
                      key={r.requirement_id}
                      className="rounded-lg border border-slate-200 p-3 text-sm space-y-1"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold">{r.requirement_id}</span>
                        <RequirementStateBadge state={r.state} />
                        <ApprovalStatusBadge status={r.approval_status} />
                        <span className="font-semibold text-slate-900">{r.title}</span>
                      </div>
                      <p className="text-xs text-slate-700">{r.description}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
