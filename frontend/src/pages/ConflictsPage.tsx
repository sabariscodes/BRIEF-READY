import React, { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Loader2, ShieldAlert } from 'lucide-react';
import { extractApiError, runDiffGate } from '../api/client';
import { useProjectStore } from '../context/ProjectContext';
import { EmptyProjectBanner, ErrorAlert } from '../components/StatusBadges';
import type { ConflictResolutionAction } from '../types/briefready';

export const ConflictsPage: React.FC = () => {
  const { activeProject, upsertProject, loadSeedDemo } = useProjectStore();
  const [customTexts, setCustomTexts] = useState<Record<string, string>>({});
  const [rationales, setRationales] = useState<Record<string, string>>({});
  const [reviewer, setReviewer] = useState('Rajeswaran D');
  const [loadingId, setLoadingId] = useState<string | null>(null);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const resolvingRef = useRef(false);

  if (!activeProject) {
    return <EmptyProjectBanner onLoadDemo={loadSeedDemo} />;
  }

  const stagedChangeCount = activeProject.pending_diff
    ? activeProject.pending_diff.lines.filter((l) => l.change_type !== 'unchanged').length
    : 0;

  const resolveConflict = async (conflictId: string, resolution: ConflictResolutionAction) => {
    if (resolvingRef.current) return;
    setError(null);
    setNotice(null);
    if (resolution === 'MergeCustom' && !(customTexts[conflictId] || '').trim()) {
      setError({
        code: 'CUSTOM_MERGE_TEXT_REQUIRED',
        message: 'Provide custom merged requirement text before selecting Merge Custom.',
      });
      return;
    }
    resolvingRef.current = true;
    setLoadingId(conflictId);
    try {
      const gateAction = resolution === 'RequestClarification' ? 'RequestClarification' : 'ApproveMerge';
      const res = await runDiffGate({
        project_context: activeProject,
        action: 'apply_gate',
        gate_decision: {
          action: gateAction,
          conflict_resolutions: [
            {
              conflict_id: conflictId,
              resolution,
              custom_merged_text: customTexts[conflictId],
              rationale: rationales[conflictId] || `Resolved ${conflictId} via ${resolution}`,
              owner: reviewer || 'Developer',
            },
          ],
          approved_req_ids: [],
          rejected_req_ids: [],
          reviewer: reviewer || 'Developer',
          note: `Conflict ${conflictId} resolved with ${resolution}`,
        },
      });
      upsertProject(res.project_context);
      setNotice(`Conflict ${conflictId} resolved (${resolution}).`);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      resolvingRef.current = false;
      setLoadingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Conflict Cards</h1>
          <p className="text-sm text-slate-600">
            Approved scope stays locked until you choose.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="font-semibold text-slate-600">Reviewer:</span>
          <input
            type="text"
            value={reviewer}
            onChange={(e) => setReviewer(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
          />
        </div>
      </div>

      <ErrorAlert error={error} />
      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900 font-medium flex flex-wrap items-center justify-between gap-3">
          <span>{notice}</span>
          <div className="flex flex-wrap gap-2">
            <Link
              to="/diff"
              className="px-3 py-1 rounded bg-white border border-emerald-300 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
            >
              Open Scope Diff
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

      {activeProject.conflicts.length === 0 ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center space-y-3">
          <CheckCircle2 className="w-8 h-8 text-emerald-600 mx-auto" />
          <div className="text-base font-semibold text-slate-900">No Conflicts Detected</div>
          <p className="text-sm text-slate-600">
            {stagedChangeCount > 0
              ? `${stagedChangeCount} non-conflicting staged change(s) are waiting in Scope Diff.`
              : 'All requirements are clear of contradictions.'}
          </p>
          <div className="flex flex-wrap items-center justify-center gap-2">
            {stagedChangeCount > 0 ? (
              <Link
                to="/diff"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-700 text-white text-xs font-semibold hover:bg-blue-800"
              >
                Review Scope Diff ({stagedChangeCount}) <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            ) : (
              <Link
                to="/diff"
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white text-slate-800 text-xs font-semibold hover:bg-slate-50"
              >
                Open Scope Diff
              </Link>
            )}
            <Link
              to="/updates"
              className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-semibold ${
                stagedChangeCount > 0
                  ? 'border border-slate-300 bg-white text-slate-800 hover:bg-slate-50'
                  : 'bg-blue-700 text-white hover:bg-blue-800'
              }`}
            >
              Add Follow-Up Client Reply <ArrowRight className="w-3.5 h-3.5" />
            </Link>
            <Link
              to="/brief"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-slate-300 bg-white text-slate-800 text-xs font-semibold hover:bg-slate-50"
            >
              Approved Brief
            </Link>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          {activeProject.conflicts.map((card) => (
            <div
              key={card.conflict_id}
              className={`rounded-xl border-2 p-6 space-y-4 ${
                card.status === 'Open'
                  ? 'bg-white border-red-300'
                  : 'bg-slate-50 border-slate-200'
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <ShieldAlert
                    className={`w-5 h-5 ${card.status === 'Open' ? 'text-red-600' : 'text-emerald-600'}`}
                  />
                  <span className="font-mono text-sm font-bold text-slate-900">
                    {card.conflict_id}
                  </span>
                  <span
                    className={`px-2 py-0.5 text-xs font-bold rounded ${
                      card.status === 'Open'
                        ? 'bg-red-100 text-red-800'
                        : 'bg-emerald-100 text-emerald-800'
                    }`}
                  >
                    {card.status === 'Open' ? 'HELD OPEN (v1 INTACT)' : `RESOLVED (${card.resolution_choice})`}
                  </span>
                  <span className="text-xs font-mono text-slate-500">
                    Affected: {card.affected_requirement_ids.join(', ')} (v{card.current_version})
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
                <div className="rounded-lg border border-emerald-200 bg-emerald-50/60 p-4 space-y-1">
                  <div className="text-xs font-bold uppercase text-emerald-800">
                    Approved (Locked)
                  </div>
                  <p className="text-slate-900 font-medium">{card.original_approved_statement}</p>
                </div>
                <div className="rounded-lg border border-red-200 bg-red-50/60 p-4 space-y-1">
                  <div className="flex items-center justify-between gap-2 text-xs font-bold uppercase text-red-800">
                    <span>New Reply ({card.new_input_id})</span>
                    <span className={card.new_quote_verified ? 'text-teal-700' : 'text-red-700'}>
                      {card.new_quote_verified ? 'Verified' : 'Unverified'}
                    </span>
                  </div>
                  <p className="text-slate-900 font-medium">"{card.new_client_statement}"</p>
                </div>
              </div>

              <div className="text-xs text-slate-700 bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-1">
                <div>
                  <strong>Explanation:</strong> {card.conflict_explanation}
                </div>
                <div>
                  <strong>Downstream Impact:</strong>{' '}
                  {card.downstream_impact.length > 0 ? card.downstream_impact.join(', ') : 'Direct item only'}
                </div>
                <div>
                  <strong>Proposed Resolution:</strong> {card.proposed_resolution}
                </div>
              </div>

              {card.status === 'Open' && (
                <div className="space-y-3 pt-2 border-t border-slate-200">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <input
                      type="text"
                      value={rationales[card.conflict_id] || ''}
                      onChange={(e) =>
                        setRationales((prev) => ({ ...prev, [card.conflict_id]: e.target.value }))
                      }
                      placeholder="Decision rationale..."
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                    />
                    <input
                      type="text"
                      value={customTexts[card.conflict_id] || ''}
                      onChange={(e) =>
                        setCustomTexts((prev) => ({ ...prev, [card.conflict_id]: e.target.value }))
                      }
                      placeholder="Optional custom merged wording (for Merge Custom)..."
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                    />
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={loadingId !== null}
                      onClick={() => resolveConflict(card.conflict_id, 'AdoptNew')}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-700 text-white text-xs font-semibold hover:bg-blue-800 disabled:opacity-60"
                    >
                      {loadingId === card.conflict_id && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                      Adopt New Client Scope (Merge v{activeProject.version + 1})
                    </button>
                    <button
                      type="button"
                      disabled={loadingId !== null}
                      onClick={() => resolveConflict(card.conflict_id, 'KeepApproved')}
                      className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-slate-800 text-xs font-semibold hover:bg-slate-50"
                    >
                      Keep v{card.current_version}
                    </button>
                    <button
                      type="button"
                      disabled={loadingId !== null}
                      onClick={() => resolveConflict(card.conflict_id, 'MergeCustom')}
                      className="px-3.5 py-2 rounded-lg bg-teal-700 text-white text-xs font-semibold hover:bg-teal-800"
                    >
                      Merge Custom
                    </button>
                    <button
                      type="button"
                      disabled={loadingId !== null}
                      onClick={() => resolveConflict(card.conflict_id, 'RequestClarification')}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-amber-300 bg-amber-50 text-amber-900 text-xs font-semibold hover:bg-amber-100 disabled:opacity-60"
                    >
                      {loadingId === card.conflict_id && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                      Request Clarification
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Flow Navigation */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-200">
        <Link
          to="/updates"
          className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          ← Back to Client Reply
        </Link>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/diff"
            className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-800 hover:bg-slate-50"
          >
            {stagedChangeCount > 0 ? `Open Scope Diff (${stagedChangeCount})` : 'Open Scope Diff'}
          </Link>
          <Link
            to="/brief"
            className="inline-flex items-center gap-2 px-5 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800"
          >
            <span>Approved Brief</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      </div>
    </div>
  );
};
