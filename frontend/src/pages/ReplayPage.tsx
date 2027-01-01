import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, History, Loader2 } from 'lucide-react';
import { extractApiError, fetchApprovedBrief } from '../api/client';
import { useProjectStore } from '../context/ProjectContext';
import {
  ApprovalStatusBadge,
  EmptyProjectBanner,
  ErrorAlert,
  RequirementStateBadge,
} from '../components/StatusBadges';
import type { BriefResponse } from '../types/briefready';
import {
  getTimelineSnapshotKey,
  getTimelineSnapshots,
} from '../utils/snapshotTimeline';

function formatTriggerLabel(trigger: string): string {
  const labels: Record<string, string> = {
    M1_ANALYZE: 'Initial Intake',
    M3_HUMAN_DECISION: 'Decision Recorded',
    M5_APPROVE_MERGE: 'Changes Merged',
    M5_KEEP_PREVIOUS: 'Kept Previous Version',
    M5_REQUEST_CLARIFICATION: 'Clarification Requested',
    SEED_DEMO_INIT: 'Demo Loaded',
  };
  return labels[trigger] || trigger.replace(/_/g, ' ').toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
}

export const ReplayPage: React.FC = () => {
  const { activeProject, loadSeedDemo } = useProjectStore();
  const [selectedVer, setSelectedVer] = useState<number | null>(null);
  const [replayData, setReplayData] = useState<BriefResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);

  const snapshots = useMemo(
    () => (activeProject ? getTimelineSnapshots(activeProject) : []),
    [activeProject]
  );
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
  const conflictDecisions = (snap?.decisions ?? []).filter(
    (d) => Boolean(d.conflict_id) || d.selected_option.startsWith('Conflict Resolution')
  );
  const historicalActivity = snap?.activity_log ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Decision Replay</h1>
          <p className="text-sm text-slate-600">
            View approved scope and scores at any earlier version.
          </p>
        </div>
        <Link
          to="/brief"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800"
        >
          <span>Open Approved Brief</span>
          <ArrowRight className="w-4 h-4" />
        </Link>
      </div>

      <ErrorAlert error={error} />

      {snapshots.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center text-sm text-slate-600">
          No snapshots saved yet.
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
                key={getTimelineSnapshotKey(s)}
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
                <div className="text-xs font-medium text-slate-700 mt-1">
                  {formatTriggerLabel(s.trigger_action)}
                </div>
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

                {snap.conflicts.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-xs font-semibold uppercase text-slate-500">
                      Conflict States in v{snap.version} ({snap.conflicts.length})
                    </div>
                    {snap.conflicts.map((card) => (
                      <div
                        key={card.conflict_id}
                        className="rounded-lg border border-slate-200 p-3 text-xs space-y-1"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono font-bold text-slate-900">
                            {card.conflict_id}
                          </span>
                          <span
                            className={`px-2 py-0.5 rounded font-semibold border ${
                              card.status === 'Resolved'
                                ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                                : 'bg-red-50 text-red-800 border-red-200'
                            }`}
                          >
                            {card.status === 'Resolved'
                              ? `RESOLVED (${card.resolution_choice})`
                              : 'OPEN'}
                          </span>
                          {card.resolved_by && (
                            <span className="text-slate-600">Reviewer: {card.resolved_by}</span>
                          )}
                          {card.resolved_at && (
                            <span className="text-slate-500">
                              {new Date(card.resolved_at).toLocaleString()}
                            </span>
                          )}
                        </div>
                        <div>
                          <strong>Original:</strong> {card.original_approved_statement}
                        </div>
                        {card.downstream_impact.length > 0 && (
                          <div>
                            <strong>Downstream:</strong> {card.downstream_impact.join(', ')}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {conflictDecisions.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-xs font-semibold uppercase text-slate-500">
                      Conflict Resolution Decisions in v{snap.version} ({conflictDecisions.length})
                    </div>
                    {conflictDecisions.map((d) => (
                      <div
                        key={d.decision_id}
                        className="rounded-lg border border-slate-200 p-3 text-xs space-y-1"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono font-bold text-slate-900">
                            {d.conflict_id || d.requirement_id}
                          </span>
                          <span className="px-2 py-0.5 rounded bg-blue-50 text-blue-800 border border-blue-200 font-semibold">
                            {d.resolution_choice || d.selected_option}
                          </span>
                          <span className="text-slate-600">Requirement: {d.requirement_id}</span>
                          <span className="text-slate-600">Reviewer: {d.owner}</span>
                          <span className="text-slate-500">
                            {new Date(d.timestamp).toLocaleString()}
                          </span>
                        </div>
                        <div>
                          <strong>Rationale:</strong> {d.rationale}
                        </div>
                        {(d.downstream_impact?.length ?? 0) > 0 && (
                          <div>
                            <strong>Downstream:</strong> {(d.downstream_impact ?? []).join(', ')}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {historicalActivity.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-xs font-semibold uppercase text-slate-500">
                      Activity (v{snap.version})
                    </div>
                    <ul className="divide-y divide-slate-100 rounded-lg border border-slate-200">
                      {historicalActivity.map((entry) => (
                        <li
                          key={entry.activity_id}
                          className="p-2.5 text-xs flex flex-wrap justify-between gap-2"
                        >
                          <div>
                            <span className="font-semibold text-slate-700">{entry.module}:</span>{' '}
                            {entry.summary}
                          </div>
                          <span className="text-slate-500">
                            {entry.actor} • {new Date(entry.timestamp).toLocaleString()}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
