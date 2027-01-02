import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowRight, Check, Loader2, Sparkles, Split } from 'lucide-react';
import { extractApiError, runReadingsEndpoint } from '../api/client';
import { useProjectStore } from '../context/ProjectContext';
import {
  EmptyProjectBanner,
  ErrorAlert,
  RequirementStateBadge,
} from '../components/StatusBadges';
import type { ReviewStatus } from '../types/briefready';
import { evaluateInterpretationContext } from '../utils/decisionContext';
import { formatReviewStatus } from '../utils/reviewLabels';

export const ReadingsPage: React.FC = () => {
  const { activeProject, upsertProject, loadSeedDemo } = useProjectStore();
  const [searchParams] = useSearchParams();
  const initialReq = searchParams.get('req');

  const candidateReqs = useMemo(() => {
    if (!activeProject) return [];
    const list = [...activeProject.requirements];
    list.sort((a, b) => {
      const aUnclear = a.state === 'Unclear' ? 0 : 1;
      const bUnclear = b.state === 'Unclear' ? 0 : 1;
      return aUnclear - bUnclear;
    });
    return list;
  }, [activeProject]);

  const [selectedReqId, setSelectedReqId] = useState<string>(initialReq || '');

  useEffect(() => {
    const reqParam = searchParams.get('req');
    if (reqParam) {
      setSelectedReqId(reqParam);
    }
  }, [searchParams]);
  const [customText, setCustomText] = useState('');
  const [showCustom, setShowCustom] = useState(false);
  const [rationale, setRationale] = useState('');
  const [owner, setOwner] = useState('Rajeswaran D');
  const [loading, setLoading] = useState(false);
  const [submittingChoice, setSubmittingChoice] = useState<ReviewStatus | null>(null);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const decisionSubmittingRef = useRef(false);

  if (!activeProject) {
    return <EmptyProjectBanner onLoadDemo={loadSeedDemo} />;
  }

  const activeReqId =
    candidateReqs.find((r) => r.requirement_id === selectedReqId)?.requirement_id ||
    candidateReqs[0]?.requirement_id ||
    '';
  const currentReq = candidateReqs.find((r) => r.requirement_id === activeReqId) || null;
  const currentInterp =
    activeProject.interpretations.find((i) => i.requirement_id === activeReqId) || null;
  const interpretationContext = evaluateInterpretationContext(
    currentInterp,
    activeProject.requirements,
    activeProject.version,
    activeProject.decisions
  );
  const unclearReqs = candidateReqs.filter((r) => r.state === 'Unclear');
  const openConflictCount = activeProject.conflicts.filter((c) => c.status === 'Open').length;
  const resolvedUnclearCount = candidateReqs.filter((r) =>
    activeProject.interpretations.some(
      (i) => i.requirement_id === r.requirement_id && i.review_status !== 'Pending'
    )
  ).length;
  const nextUnclearReq =
    unclearReqs.find((r) => {
      if (r.requirement_id === activeReqId) return false;
      const interp = activeProject.interpretations.find(
        (i) => i.requirement_id === r.requirement_id
      );
      return !interp || interp.review_status === 'Pending';
    }) || null;
  const isCurrentDecided =
    currentInterp !== null && currentInterp.review_status !== 'Pending';

  const handleGenerate = async () => {
    if (!activeReqId) return;
    setError(null);
    setNotice(null);
    setLoading(true);
    try {
      const res = await runReadingsEndpoint({
        project_context: activeProject,
        requirement_id: activeReqId,
        action: 'generate',
      });
      upsertProject(res.project_context);
      setNotice(
        `Generated Two Readings for ${activeReqId} with deterministic Scope Strips (P=${res.interpretation.scope_strip.priority_score_p.toFixed(2)}).`
      );
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  const handleDecision = async (choice: ReviewStatus) => {
    if (!activeReqId || decisionSubmittingRef.current) return;
    if (choice === 'Custom' && !customText.trim()) {
      setError({
        code: 'CUSTOM_EXPLANATION_REQUIRED',
        message: 'Enter your alternative explanation before submitting Other / Explain.',
      });
      return;
    }
    setError(null);
    setNotice(null);
    decisionSubmittingRef.current = true;
    setLoading(true);
    setSubmittingChoice(choice);
    try {
      const res = await runReadingsEndpoint({
        project_context: activeProject,
        requirement_id: activeReqId,
        action: 'decide',
        human_decision: {
          selected_option: choice,
          rationale: rationale.trim() || `Human selected ${choice}`,
          owner: owner.trim() || 'Developer',
          custom_explanation: choice === 'Custom' ? customText.trim() : undefined,
        },
      });
      upsertProject(res.project_context);
      setShowCustom(false);
      setNotice(
        `Recorded human decision '${choice}' (${formatReviewStatus(choice)}) for ${activeReqId}${res.project_context.version ? ` (v${res.project_context.version})` : ''}.`
      );
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      decisionSubmittingRef.current = false;
      setLoading(false);
      setSubmittingChoice(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Two Readings Comparison</h1>
          <p className="text-sm text-slate-600">
            Compare two options and their scope impact.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <select
            aria-label="Target Requirement"
            value={activeReqId}
            onChange={(e) => setSelectedReqId(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium"
          >
            {candidateReqs.map((r) => (
              <option key={r.requirement_id} value={r.requirement_id}>
                {r.requirement_id} [{r.state}] — {r.title}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={handleGenerate}
            disabled={loading || !activeReqId}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800 disabled:opacity-60"
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
            <span>{currentInterp ? 'Re-Generate Readings' : 'Generate Two Readings'}</span>
          </button>
        </div>
      </div>

      <ErrorAlert error={error} />
      <div className="bg-white border border-slate-200 rounded-xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex flex-wrap items-center gap-3 text-slate-700">
          <span className="font-semibold text-slate-900">Decision Progress:</span>
          <span>
            <strong>{resolvedUnclearCount}</strong> decided
          </span>
          <span>•</span>
          <span>
            <strong>{unclearReqs.length}</strong> still unclear
          </span>
          {openConflictCount > 0 && (
            <>
              <span>•</span>
              <Link to="/conflicts" className="font-semibold text-red-700 hover:underline">
                {openConflictCount} open conflict(s)
              </Link>
            </>
          )}
        </div>
        {nextUnclearReq && (
          <button
            type="button"
            onClick={() => {
              setSelectedReqId(nextUnclearReq.requirement_id);
              setNotice(null);
            }}
            className="inline-flex items-center gap-1 font-semibold text-blue-700 hover:underline"
          >
            Jump to next unclear: {nextUnclearReq.requirement_id}
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-900 font-medium flex flex-wrap items-center justify-between gap-3">
          <span>{notice}</span>
          <div className="flex flex-wrap gap-2">
            {!isCurrentDecided ? (
              <>
                <Link
                  to={`/decisions?req=${activeReqId}`}
                  className="inline-flex items-center gap-1 px-3 py-1 rounded bg-emerald-700 text-white text-xs font-semibold hover:bg-emerald-800"
                >
                  Compare Trade-Offs <ArrowRight className="w-3.5 h-3.5" />
                </Link>
                <Link
                  to="/updates"
                  className="px-3 py-1 rounded bg-white border border-emerald-300 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
                >
                  Client Reply
                </Link>
              </>
            ) : nextUnclearReq ? (
              <>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedReqId(nextUnclearReq.requirement_id);
                    setNotice(null);
                  }}
                  className="inline-flex items-center gap-1 px-3 py-1 rounded bg-emerald-700 text-white text-xs font-semibold hover:bg-emerald-800"
                >
                  Next Unclear: {nextUnclearReq.requirement_id}{' '}
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
                <Link
                  to={`/decisions?req=${activeReqId}`}
                  className="px-3 py-1 rounded bg-white border border-emerald-300 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
                >
                  View Trade-Offs
                </Link>
              </>
            ) : (
              <>
                <Link
                  to="/brief"
                  className="inline-flex items-center gap-1 px-3 py-1 rounded bg-emerald-700 text-white text-xs font-semibold hover:bg-emerald-800"
                >
                  View Approved Brief <ArrowRight className="w-3.5 h-3.5" />
                </Link>
                <Link
                  to="/updates"
                  className="px-3 py-1 rounded bg-white border border-emerald-300 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
                >
                  Add Client Reply
                </Link>
              </>
            )}
          </div>
        </div>
      )}

      {interpretationContext.stale && (
        <div
          role="status"
          className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950 space-y-1"
        >
          <div className="font-semibold">
            Approved interpretation used an earlier project context
          </div>
          <p>{interpretationContext.message}</p>
          <p className="text-xs text-amber-900">
            Original approved decision wording and evidence are preserved below.
          </p>
        </div>
      )}

      {currentReq && (
        <div className="bg-white border border-slate-200 rounded-xl p-4 flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-slate-900 text-white">
                {currentReq.requirement_id}
              </span>
              <RequirementStateBadge state={currentReq.state} />
              <span className="text-sm font-semibold text-slate-900">{currentReq.title}</span>
            </div>
            <p className="text-xs text-slate-600">
              Current requirement context (v{activeProject.version}): {currentReq.description}
            </p>
            <p className="text-xs text-slate-600">
              Source quote:{' '}
              <span className="italic">
                {currentReq.source_quote ? `"${currentReq.source_quote}"` : '(no verbatim quote)'}
              </span>
            </p>
          </div>
          {currentInterp && (
            <div className="flex items-center gap-3 text-xs">
              <span
                className="px-2.5 py-1 rounded bg-blue-50 text-blue-800 border border-blue-200 font-semibold"
                title={`Blocking ${currentInterp.scope_strip.blocking_impact_b.toFixed(2)} · Scope Gap ${currentInterp.scope_strip.scope_divergence_d.toFixed(2)}`}
              >
                Priority {currentInterp.scope_strip.priority_score_p.toFixed(2)}
              </span>
              <span className="px-2.5 py-1 rounded bg-slate-100 text-slate-700 border border-slate-200 font-medium">
                Status: {formatReviewStatus(currentInterp.review_status)}
              </span>
            </div>
          )}
        </div>
      )}

      {!currentInterp ? (
        <div className="bg-white border border-slate-200 rounded-xl p-8 text-center space-y-3">
          <Split className="w-8 h-8 text-blue-600 mx-auto" />
          <h3 className="text-base font-semibold text-slate-900">
            No Two Readings Generated for {activeReqId} Yet
          </h3>
          <p className="text-sm text-slate-600 max-w-lg mx-auto">
            Generate two practical options to compare scope impact side-by-side.
          </p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Reading A */}
            <div className="bg-white border-2 border-blue-200 rounded-xl p-5 flex flex-col justify-between space-y-4">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-blue-700">
                    Reading A
                  </span>
                  {interpretationContext.stale && (
                    <span className="text-[10px] font-semibold uppercase tracking-wide text-amber-800 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded">
                      Original decision context
                    </span>
                  )}
                  {currentInterp.review_status === 'SelectedA' && (
                    <span className="inline-flex items-center gap-1 text-xs font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                      <Check className="w-3.5 h-3.5" /> Selected
                    </span>
                  )}
                </div>
                <h3 className="text-lg font-bold text-slate-900">
                  {currentInterp.reading_a.interpretation_title}
                </h3>
                <p className="text-sm text-slate-700">{currentInterp.reading_a.summary}</p>
                <div className="space-y-1">
                  <div className="text-xs font-semibold text-slate-600">Implied Functionality</div>
                  <ul className="list-disc pl-5 text-sm text-slate-700 space-y-0.5">
                    {currentInterp.reading_a.implied_functionality.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))}
                  </ul>
                </div>
                <div className="space-y-1 text-xs text-slate-600 pt-1">
                  <div>
                    <strong>Includes:</strong>{' '}
                    {currentInterp.reading_a.scope_inclusions.join(', ') || '—'}
                  </div>
                  <div>
                    <strong>Excludes:</strong>{' '}
                    {currentInterp.reading_a.scope_exclusions.join(', ') || '—'}
                  </div>
                  <div>
                    <strong>Assumptions:</strong>{' '}
                    {currentInterp.reading_a.assumptions.join(', ') || '—'}
                  </div>
                  <div>
                    <strong>Dependencies:</strong>{' '}
                    {currentInterp.reading_a.dependencies.join(', ') || '—'}
                  </div>
                </div>
              </div>

              <div className="space-y-3">
                <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs space-y-1">
                  <div className="font-semibold text-slate-700">Scope Impact</div>
                  <div className="flex flex-wrap gap-3 font-mono text-slate-900">
                    <span>+{currentInterp.scope_strip.reading_a_screens} screens</span>
                    <span>•</span>
                    <span>+{currentInterp.scope_strip.reading_a_tables} tables</span>
                    <span>•</span>
                    <span>{currentInterp.scope_strip.reading_a_dependencies} deps</span>
                  </div>
                  {currentInterp.scope_strip.downstream_affected_ids.length > 0 && (
                    <div className="text-[11px] text-slate-500">
                      Blocks: {currentInterp.scope_strip.downstream_affected_ids.join(', ')}
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleDecision('SelectedA')}
                  className="w-full py-2.5 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800 disabled:opacity-60"
                >
                  Select Reading A
                </button>
              </div>
            </div>

            {/* Reading B */}
            <div className="bg-white border-2 border-teal-200 rounded-xl p-5 flex flex-col justify-between space-y-4">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-teal-700">
                    Reading B
                  </span>
                  {interpretationContext.stale && (
                    <span className="text-[10px] font-semibold uppercase tracking-wide text-amber-800 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded">
                      Original decision context
                    </span>
                  )}
                  {currentInterp.review_status === 'SelectedB' && (
                    <span className="inline-flex items-center gap-1 text-xs font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                      <Check className="w-3.5 h-3.5" /> Selected
                    </span>
                  )}
                </div>
                <h3 className="text-lg font-bold text-slate-900">
                  {currentInterp.reading_b.interpretation_title}
                </h3>
                <p className="text-sm text-slate-700">{currentInterp.reading_b.summary}</p>
                <div className="space-y-1">
                  <div className="text-xs font-semibold text-slate-600">Implied Functionality</div>
                  <ul className="list-disc pl-5 text-sm text-slate-700 space-y-0.5">
                    {currentInterp.reading_b.implied_functionality.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))}
                  </ul>
                </div>
                <div className="space-y-1 text-xs text-slate-600 pt-1">
                  <div>
                    <strong>Includes:</strong>{' '}
                    {currentInterp.reading_b.scope_inclusions.join(', ') || '—'}
                  </div>
                  <div>
                    <strong>Excludes:</strong>{' '}
                    {currentInterp.reading_b.scope_exclusions.join(', ') || '—'}
                  </div>
                  <div>
                    <strong>Assumptions:</strong>{' '}
                    {currentInterp.reading_b.assumptions.join(', ') || '—'}
                  </div>
                  <div>
                    <strong>Dependencies:</strong>{' '}
                    {currentInterp.reading_b.dependencies.join(', ') || '—'}
                  </div>
                </div>
              </div>

              <div className="space-y-3">
                <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs space-y-1">
                  <div className="font-semibold text-slate-700">Scope Impact</div>
                  <div className="flex flex-wrap gap-3 font-mono text-slate-900">
                    <span>+{currentInterp.scope_strip.reading_b_screens} screens</span>
                    <span>•</span>
                    <span>+{currentInterp.scope_strip.reading_b_tables} tables</span>
                    <span>•</span>
                    <span>{currentInterp.scope_strip.reading_b_dependencies} deps</span>
                  </div>
                  {currentInterp.scope_strip.downstream_affected_ids.length > 0 && (
                    <div className="text-[11px] text-slate-500">
                      Blocks: {currentInterp.scope_strip.downstream_affected_ids.join(', ')}
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleDecision('SelectedB')}
                  className="w-full py-2.5 rounded-lg bg-teal-700 text-white text-sm font-semibold hover:bg-teal-800 disabled:opacity-60"
                >
                  Select Reading B
                </button>
              </div>
            </div>
          </div>

          {/* Non-Binary Decision Controls + Human Rationale */}
          <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Reason
                </label>
                <input
                  type="text"
                  value={rationale}
                  onChange={(e) => setRationale(e.target.value)}
                  placeholder="Brief reason for this choice..."
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Decision Owner
                </label>
                <input
                  type="text"
                  value={owner}
                  onChange={(e) => setOwner(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <span className="text-xs font-semibold text-slate-600">More options:</span>
              <button
                type="button"
                disabled={loading}
                onClick={() => handleDecision('SelectedBoth')}
                className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-800 hover:bg-slate-50"
              >
                Select Both (A + B)
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => setShowCustom((s) => !s)}
                className="px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-800 hover:bg-slate-50"
              >
                Other / Explain
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => handleDecision('Unsure')}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-amber-300 bg-amber-50 text-xs font-semibold text-amber-900 hover:bg-amber-100 disabled:opacity-60"
              >
                {submittingChoice === 'Unsure' && (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                )}
                {submittingChoice === 'Unsure'
                  ? 'Requesting Clarification...'
                  : 'Unsure / Request Clarification'}
              </button>
            </div>

            {showCustom && (
              <div className="flex flex-wrap gap-2 pt-2">
                <input
                  type="text"
                  value={customText}
                  onChange={(e) => setCustomText(e.target.value)}
                  placeholder="Specify alternative scope (e.g., Guest checkout with optional magic-link lookup)..."
                  className="flex-1 min-w-[260px] rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleDecision('Custom')}
                  className="px-4 py-2 rounded-lg bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800"
                >
                  Save Custom Decision
                </button>
              </div>
            )}
            <p className="text-[11px] text-slate-500 pt-1">
              Choosing an option approves this requirement immediately and saves a new version.
              Later client replies go through Conflicts and Scope Diff before merging.
            </p>
          </div>
        </>
      )}

      {/* Flow Navigation */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-200">
        <Link
          to="/analysis"
          className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          ← Back to Requirements
        </Link>
        <div className="flex flex-wrap gap-2">
          {!isCurrentDecided ? (
            <>
              <Link
                to="/updates"
                className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-800 hover:bg-slate-50"
              >
                Client Reply
              </Link>
              <Link
                to={activeReqId ? `/decisions?req=${activeReqId}` : '/decisions'}
                className="inline-flex items-center gap-2 px-5 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800"
              >
                <span>Compare Trade-Offs</span>
                <ArrowRight className="w-4 h-4" />
              </Link>
            </>
          ) : nextUnclearReq ? (
            <>
              <Link
                to={activeReqId ? `/decisions?req=${activeReqId}` : '/decisions'}
                className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-800 hover:bg-slate-50"
              >
                Open Decision Support
              </Link>
              <Link
                to="/updates"
                className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-800 hover:bg-slate-50"
              >
                Client Reply
              </Link>
              <button
                type="button"
                onClick={() => {
                  setSelectedReqId(nextUnclearReq.requirement_id);
                  setNotice(null);
                }}
                className="inline-flex items-center gap-2 px-5 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800"
              >
                <span>Next Unclear: {nextUnclearReq.requirement_id}</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </>
          ) : (
            <>
              <Link
                to={activeReqId ? `/decisions?req=${activeReqId}` : '/decisions'}
                className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-800 hover:bg-slate-50"
              >
                Open Decision Support
              </Link>
              <Link
                to="/updates"
                className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-800 hover:bg-slate-50"
              >
                Add Client Reply
              </Link>
              <Link
                to="/brief"
                className="inline-flex items-center gap-2 px-5 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800"
              >
                <span>Next: Approved Brief</span>
                <ArrowRight className="w-4 h-4" />
              </Link>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
