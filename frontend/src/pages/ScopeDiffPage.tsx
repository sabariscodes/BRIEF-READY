import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  GitPullRequest,
  Loader2,
  MinusCircle,
  PlusCircle,
  RefreshCw,
} from 'lucide-react';
import { extractApiError, runDiffGate } from '../api/client';
import { useProjectStore } from '../context/ProjectContext';
import { EmptyProjectBanner, ErrorAlert } from '../components/StatusBadges';
import type { DiffKind, GateAction, ScopeDiffLine, ScopeDiffProposal } from '../types/briefready';

const SELECTABLE_DIFF_TYPES: ReadonlyArray<DiffKind> = ['added', 'modified', 'removed'];

function getSelectableDiffIds(proposal: ScopeDiffProposal | null): string[] {
  if (!proposal) return [];
  return proposal.lines
    .filter((line) => SELECTABLE_DIFF_TYPES.includes(line.change_type))
    .map((line) => line.requirement_id);
}

function getChangeExplanation(line: ScopeDiffLine): string | null {
  if (line.change_reason?.trim()) return line.change_reason.trim();
  if (line.change_type === 'conflicting') {
    return line.conflict_id
      ? `Open conflict ${line.conflict_id} holds a contradiction with the existing requirement.`
      : 'Requirement has an unresolved conflict needing human resolution.';
  }
  if (line.change_type === 'modified') {
    const reasons: string[] = [];
    if ((line.previous_text || '') !== (line.proposed_text || '')) {
      reasons.push('Requirement description differs from the base snapshot.');
    }
    if (line.previous_state !== line.proposed_state) {
      reasons.push(
        `Status changed from ${line.previous_state || 'none'} to ${line.proposed_state || 'none'}.`
      );
    }
    return reasons.length > 0
      ? reasons.join(' ')
      : 'Requirement content or evidence differs from the base snapshot.';
  }
  return null;
}

export const ScopeDiffPage: React.FC = () => {
  const { activeProject, upsertProject, loadSeedDemo } = useProjectStore();
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [reviewer, setReviewer] = useState('Rajeswaran D');
  const [note, setNote] = useState('');
  const [showUnchanged, setShowUnchanged] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const diff = activeProject?.pending_diff ?? null;

  useEffect(() => {
    setSelectedIds(getSelectableDiffIds(diff));
  }, [diff?.diff_id, diff?.workflow_stage]);

  if (!activeProject) {
    return <EmptyProjectBanner onLoadDemo={loadSeedDemo} />;
  }

  const selectableIds = getSelectableDiffIds(diff);
  const activeSelectedIds = selectedIds.filter((id) => selectableIds.includes(id));
  const genuineLines = diff
    ? diff.lines.filter((line) => line.change_type !== 'unchanged')
    : [];
  const unchangedLines = diff
    ? diff.lines.filter((line) => line.change_type === 'unchanged')
    : [];
  const displayedLines = showUnchanged && diff ? diff.lines : genuineLines;
  const hasGenuineChanges = genuineLines.length > 0;

  const handleComputeDiff = async () => {
    setError(null);
    setNotice(null);
    setLoading(true);
    try {
      const res = await runDiffGate({
        project_context: activeProject,
        action: 'compute',
      });
      upsertProject(res.project_context);
      const selectable = getSelectableDiffIds(res.scope_diff);
      setSelectedIds(selectable);
      setNotice(
        selectable.length > 0
          ? `Computed Scope Diff ${res.scope_diff.diff_id} (${selectable.length} staged change(s) selected).`
          : `Computed Scope Diff ${res.scope_diff.diff_id}. No staged additions, modifications, or removals to approve.`
      );
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  const handleGate = async (action: GateAction) => {
    setError(null);
    setNotice(null);
    if (action === 'ApproveMerge' && activeSelectedIds.length === 0) {
      setError({
        code: 'EMPTY_MERGE_SELECTION',
        message: 'No staged changes are selected. Select at least one change before approving a merge.',
      });
      return;
    }
    setLoading(true);
    try {
      const res = await runDiffGate({
        project_context: activeProject,
        action: 'apply_gate',
        gate_decision: {
          action,
          conflict_resolutions: [],
          approved_req_ids: activeSelectedIds,
          rejected_req_ids: [],
          reviewer: reviewer || 'Developer',
          note,
        },
      });
      upsertProject(res.project_context);
      const remainingSuffix = res.project_context.pending_diff
        ? ' Unselected staged changes remain pending review.'
        : '';
      setNotice(
        res.snapshot_created
          ? `Merged into v${res.snapshot_created.version} and saved Decision Replay snapshot.${remainingSuffix}`
          : `Gate action '${action}' applied cleanly.${remainingSuffix}`
      );
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  const toggleId = (id: string) => {
    setSelectedIds((prev) => {
      const cleaned = prev.filter((x) => selectableIds.includes(x));
      return cleaned.includes(id) ? cleaned.filter((x) => x !== id) : [...cleaned, id];
    });
  };

  const kindBadge = (kind: DiffKind) => {
    const map: Record<DiffKind, { cls: string; icon: React.ReactNode; label: string }> = {
      added: {
        cls: 'bg-emerald-50 text-emerald-800 border-emerald-200',
        icon: <PlusCircle className="w-3.5 h-3.5" />,
        label: 'ADDED',
      },
      modified: {
        cls: 'bg-blue-50 text-blue-800 border-blue-200',
        icon: <RefreshCw className="w-3.5 h-3.5" />,
        label: 'MODIFIED',
      },
      removed: {
        cls: 'bg-slate-100 text-slate-800 border-slate-300',
        icon: <MinusCircle className="w-3.5 h-3.5" />,
        label: 'REMOVED',
      },
      conflicting: {
        cls: 'bg-red-50 text-red-800 border-red-200',
        icon: <AlertTriangle className="w-3.5 h-3.5" />,
        label: 'CONFLICTING',
      },
      unchanged: {
        cls: 'bg-slate-50 text-slate-500 border-slate-200',
        icon: <CheckCircle2 className="w-3.5 h-3.5" />,
        label: 'UNCHANGED',
      },
    };
    const c = map[kind];
    return (
      <span className={`inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-bold rounded border ${c.cls}`}>
        {c.icon}
        <span>{c.label}</span>
      </span>
    );
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Scope Diff &amp; Approval</h1>
          <p className="text-sm text-slate-600">
            Review changes and quotes before merging.
          </p>
        </div>
        <button
          type="button"
          onClick={handleComputeDiff}
          disabled={loading}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-slate-900 text-white text-sm font-semibold hover:bg-slate-800 disabled:opacity-60"
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <GitPullRequest className="w-4 h-4" />}
          <span>Compute / Refresh Scope Diff</span>
        </button>
      </div>

      <ErrorAlert error={error} />
      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-900 font-medium flex flex-wrap items-center justify-between gap-3">
          <span>{notice}</span>
          <div className="flex flex-wrap gap-2">
            <Link
              to="/replay"
              className="px-3 py-1 rounded bg-white border border-emerald-300 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
            >
              Decision Replay
            </Link>
            <Link
              to="/brief"
              className="inline-flex items-center gap-1 px-3 py-1 rounded bg-emerald-700 text-white text-xs font-semibold hover:bg-emerald-800"
            >
              Approved Brief <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>
      )}

      {!diff ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center space-y-4">
          <GitPullRequest className="w-8 h-8 text-blue-700 mx-auto" />
          <div className="text-base font-semibold text-slate-900">No Active Diff Staged</div>
          <p className="text-sm text-slate-600 max-w-md mx-auto">
            Add a client reply or check pending requirements to create a diff.
          </p>
          <div className="flex flex-wrap justify-center gap-3">
            <Link
              to="/updates"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-700 text-white text-xs font-semibold hover:bg-blue-800"
            >
              Add Follow-Up Client Reply <ArrowRight className="w-3.5 h-3.5" />
            </Link>
            <button
              type="button"
              onClick={handleComputeDiff}
              disabled={loading}
              className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-slate-800 text-xs font-semibold hover:bg-slate-50"
            >
              Check Pending Requirements
            </button>
          </div>
        </div>
      ) : !hasGenuineChanges ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center space-y-4">
          <CheckCircle2 className="w-8 h-8 text-emerald-600 mx-auto" />
          <div className="text-base font-semibold text-slate-900">
            No Genuine Scope Changes Detected
          </div>
          <p className="text-sm text-slate-600 max-w-lg mx-auto">
            {diff.diff_id} compares Base v{diff.base_version} against Proposed v
            {diff.proposed_version}. All requirements match the base snapshot, so nothing is
            staged for approval.
          </p>
          <div className="flex flex-wrap justify-center gap-3">
            <Link
              to="/updates"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white text-slate-800 text-xs font-semibold hover:bg-slate-50"
            >
              View Client Updates
            </Link>
            <button
              type="button"
              onClick={handleComputeDiff}
              disabled={loading}
              className="px-4 py-2 rounded-lg bg-blue-700 text-white text-xs font-semibold hover:bg-blue-800 disabled:opacity-60"
            >
              Recompute Diff
            </button>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 bg-white border border-slate-200 rounded-xl p-4 text-xs">
            <div className="flex flex-wrap gap-3">
              <span className="font-mono font-bold text-slate-900">{diff.diff_id}</span>
              <span>Base v{diff.base_version} → Proposed v{diff.proposed_version}</span>
              <span className="font-semibold text-emerald-700">+{diff.summary.added || 0} Added</span>
              <span className="font-semibold text-blue-700">~{diff.summary.modified || 0} Modified</span>
              <span className="font-semibold text-red-700">!{diff.summary.conflicting || 0} Conflicting</span>
            </div>
            <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 font-semibold">
              Stage: {diff.workflow_stage}
            </span>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            {selectableIds.length === 0 ? (
              <div className="rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm text-slate-700">
                This diff contains no staged additions, modifications, or removals to approve.
              </div>
            ) : activeSelectedIds.length === 0 ? (
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2 text-sm text-amber-900">
                No changes selected — nothing will be merged. Select at least one staged change before
                clicking Approve Merge.
              </div>
            ) : (
              <div className="text-xs font-medium text-slate-600">
                {activeSelectedIds.length} of {selectableIds.length} staged change(s) selected for
                approval.
              </div>
            )}
            {unchangedLines.length > 0 && (
              <button
                type="button"
                onClick={() => setShowUnchanged((prev) => !prev)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                {showUnchanged
                  ? `Hide unchanged (${unchangedLines.length})`
                  : `Show unchanged (${unchangedLines.length})`}
              </button>
            )}
          </div>

          <div className="space-y-2.5">
            {displayedLines.map((line) => {
              const explanation = getChangeExplanation(line);
              return (
                <div
                  key={`${line.requirement_id}-${line.change_type}`}
                  className="bg-white border border-slate-200 rounded-xl p-4 space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      {SELECTABLE_DIFF_TYPES.includes(line.change_type) && (
                        <input
                          type="checkbox"
                          checked={activeSelectedIds.includes(line.requirement_id)}
                          onChange={() => toggleId(line.requirement_id)}
                          aria-label={`Select ${line.requirement_id}`}
                        />
                      )}
                      <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-slate-900 text-white">
                        {line.requirement_id}
                      </span>
                      {kindBadge(line.change_type)}
                      <span className="font-semibold text-sm text-slate-900">{line.title}</span>
                    </div>
                    <span
                      className={`text-xs font-semibold ${
                        line.quote_verified ? 'text-teal-700' : 'text-red-700'
                      }`}
                    >
                      {line.quote_verified ? 'Source Verified' : 'Unverified Quote'}
                    </span>
                  </div>

                  {line.change_type === 'added' ? (
                    <div className="rounded bg-blue-50/50 border border-blue-200 p-2.5 text-xs">
                      <div className="font-semibold text-blue-800">
                        Proposed (new requirement):
                      </div>
                      <div className="text-slate-900">{line.proposed_text}</div>
                    </div>
                  ) : line.change_type === 'removed' ? (
                    <div className="rounded bg-slate-50 border border-slate-200 p-2.5 text-xs">
                      <div className="font-semibold text-slate-500">Previous:</div>
                      <div className="text-slate-700">{line.previous_text || '(none)'}</div>
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                      <div className="rounded bg-slate-50 border border-slate-200 p-2.5">
                        <div className="font-semibold text-slate-500">Previous:</div>
                        <div className="text-slate-700">{line.previous_text || '(none)'}</div>
                      </div>
                      <div className="rounded bg-blue-50/50 border border-blue-200 p-2.5">
                        <div className="font-semibold text-blue-800">Proposed:</div>
                        <div className="text-slate-900">{line.proposed_text || '(removed)'}</div>
                      </div>
                    </div>
                  )}

                  {explanation &&
                    (line.change_type === 'modified' ||
                      line.change_type === 'conflicting') && (
                      <div className="rounded border border-slate-200 bg-slate-50 p-2.5 text-xs text-slate-600">
                        <span className="font-semibold text-slate-700">
                          Why {line.change_type === 'modified' ? 'Modified' : 'Conflicting'}:
                        </span>{' '}
                        {explanation}
                      </div>
                    )}

                  {line.change_type === 'added' && explanation && (
                    <div className="text-xs text-slate-600">
                      <span className="font-semibold text-slate-700">Why Added:</span>{' '}
                      {explanation}
                    </div>
                  )}

                  <div className="text-xs text-slate-500">
                    Evidence Quote:{' '}
                    <span className="italic">&quot;{line.source_quote || '(none)'}&quot;</span>
                    {line.downstream_impact.length > 0 && (
                      <span className="ml-3 font-mono text-slate-700">
                        Downstream Impact: {line.downstream_impact.join(', ')}
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Human Approval Gate */}
          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Approving Reviewer
                </label>
                <input
                  type="text"
                  value={reviewer}
                  onChange={(e) => setReviewer(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Note</label>
                <input
                  type="text"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Optional note..."
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
            </div>
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                disabled={loading || activeSelectedIds.length === 0}
                title={
                  activeSelectedIds.length === 0
                    ? 'Select at least one staged change before approving a merge'
                    : undefined
                }
                onClick={() => handleGate('ApproveMerge')}
                className="px-4 py-2.5 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800 disabled:opacity-60"
              >
                Approve Merge
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => handleGate('KeepPrevious')}
                className="px-4 py-2.5 rounded-lg border border-slate-300 bg-white text-slate-800 text-sm font-semibold hover:bg-slate-50"
              >
                Keep Previous Version
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => handleGate('RequestClarification')}
                className="px-4 py-2.5 rounded-lg border border-amber-300 bg-amber-50 text-amber-900 text-sm font-semibold hover:bg-amber-100"
              >
                Request Clarification
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
