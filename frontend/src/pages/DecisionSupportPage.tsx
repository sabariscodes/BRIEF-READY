import React, { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowRight, Check, Loader2, Scale } from 'lucide-react';
import { extractApiError, runReadingsEndpoint } from '../api/client';
import { useProjectStore } from '../context/ProjectContext';
import { EmptyProjectBanner, ErrorAlert } from '../components/StatusBadges';
import type { DecisionWeights, ReviewStatus } from '../types/briefready';
import { evaluateInterpretationContext } from '../utils/decisionContext';
import { formatReviewStatus, optionKeyToReviewStatus } from '../utils/reviewLabels';

export const DecisionSupportPage: React.FC = () => {
  const { activeProject, upsertProject, loadSeedDemo } = useProjectStore();
  const [weights, setWeights] = useState<DecisionWeights>({
    requirement_alignment: 0.25,
    technical_feasibility: 0.2,
    user_experience: 0.2,
    dependency_impact: 0.2,
    scalability: 0.15,
  });
  const [searchParams] = useSearchParams();
  const [selectedReqId, setSelectedReqId] = useState<string>(searchParams.get('req') || '');

  useEffect(() => {
    const reqParam = searchParams.get('req');
    if (reqParam) setSelectedReqId(reqParam);
  }, [searchParams]);
  const [loading, setLoading] = useState(false);
  const [submittingChoice, setSubmittingChoice] = useState<ReviewStatus | null>(null);
  const [owner, setOwner] = useState('Rajeswaran D');
  const [rationale, setRationale] = useState('');
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const decidingRef = useRef(false);

  if (!activeProject) {
    return <EmptyProjectBanner onLoadDemo={loadSeedDemo} />;
  }

  const interps = activeProject.interpretations;
  const activeReqId =
    interps.find((i) => i.requirement_id === selectedReqId)?.requirement_id ||
    interps[0]?.requirement_id ||
    '';
  const activeInterpretation =
    interps.find((i) => i.requirement_id === activeReqId) || null;
  const interpretationContext = evaluateInterpretationContext(
    activeInterpretation,
    activeProject.requirements,
    activeProject.version,
    activeProject.decisions
  );
  const comparison = activeProject.comparisons.find((c) => c.requirement_id === activeReqId) || null;
  const nextUnclearReq =
    activeProject.requirements.find((r) => {
      if (r.requirement_id === activeReqId || r.state !== 'Unclear') return false;
      const interp = activeProject.interpretations.find(
        (i) => i.requirement_id === r.requirement_id
      );
      return !interp || interp.review_status === 'Pending';
    }) || null;

  const handleRecalculate = async () => {
    if (!activeReqId) return;
    setError(null);
    setNotice(null);
    setLoading(true);
    try {
      const res = await runReadingsEndpoint({
        project_context: activeProject,
        requirement_id: activeReqId,
        action: 'evaluate',
        weights,
      });
      upsertProject(res.project_context);
      setNotice(`Updated trade-off scores for ${activeReqId}.`);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  const handleChooseOption = async (choice: ReviewStatus) => {
    if (!activeReqId || decidingRef.current) return;
    setError(null);
    setNotice(null);
    decidingRef.current = true;
    setLoading(true);
    setSubmittingChoice(choice);
    try {
      const res = await runReadingsEndpoint({
        project_context: activeProject,
        requirement_id: activeReqId,
        action: 'decide',
        human_decision: {
          selected_option: choice,
          rationale: rationale.trim() || `Selected ${formatReviewStatus(choice)} from trade-offs`,
          owner: owner.trim() || 'Developer',
        },
      });
      upsertProject(res.project_context);
      setNotice(
        `Saved ${formatReviewStatus(choice)} for ${activeReqId} (v${res.project_context.version}).`
      );
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      decidingRef.current = false;
      setLoading(false);
      setSubmittingChoice(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Decision Support</h1>
          <p className="text-sm text-slate-600">
            Adjust priorities to compare options. Final choice is yours.
          </p>
        </div>
        {interps.length > 0 && (
          <div className="flex flex-wrap items-center gap-3">
            <select
              aria-label="Decision Requirement"
              value={activeReqId}
              onChange={(e) => {
                setSelectedReqId(e.target.value);
                setNotice(null);
              }}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              {interps.map((i) => (
                <option key={i.interpretation_id} value={i.requirement_id}>
                  {i.requirement_id} — {formatReviewStatus(i.review_status)} (P=
                  {i.scope_strip.priority_score_p.toFixed(2)})
                </option>
              ))}
            </select>
            {activeInterpretation && (
              <span className="px-2.5 py-1 rounded bg-slate-100 text-slate-700 border border-slate-200 text-xs font-medium">
                {formatReviewStatus(activeInterpretation.review_status)}
              </span>
            )}
            <button
              type="button"
              onClick={handleRecalculate}
              disabled={loading}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800 disabled:opacity-60"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Scale className="w-4 h-4" />}
              <span>Re-Evaluate Weights</span>
            </button>
          </div>
        )}
      </div>

      <ErrorAlert error={error} />
      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 text-sm text-emerald-900 font-medium flex flex-wrap items-center justify-between gap-3">
          <span>{notice}</span>
          <div className="flex flex-wrap gap-2">
            {nextUnclearReq ? (
              <Link
                to={`/readings?req=${nextUnclearReq.requirement_id}`}
                className="inline-flex items-center gap-1 px-3 py-1 rounded bg-emerald-700 text-white text-xs font-semibold hover:bg-emerald-800"
              >
                Next Unclear: {nextUnclearReq.requirement_id}{' '}
                <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            ) : (
              <Link
                to="/brief"
                className="inline-flex items-center gap-1 px-3 py-1 rounded bg-emerald-700 text-white text-xs font-semibold hover:bg-emerald-800"
              >
                View Approved Brief <ArrowRight className="w-3.5 h-3.5" />
              </Link>
            )}
            <Link
              to="/updates"
              className="px-3 py-1 rounded bg-white border border-emerald-300 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
            >
              Add Client Reply
            </Link>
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
            Original decision evidence is preserved. Re-generate if scope changed.
          </p>
        </div>
      )}

      {/* Configurable Weights */}
      <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
        <h3 className="text-sm font-semibold text-slate-900">Priority Weights</h3>
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
          {(
            [
              ['requirement_alignment', 'Alignment'],
              ['technical_feasibility', 'Feasibility'],
              ['user_experience', 'User Experience'],
              ['dependency_impact', 'Dependencies'],
              ['scalability', 'Scalability'],
            ] as const
          ).map(([key, label]) => (
            <div key={key} className="space-y-1">
              <label className="block text-xs font-medium text-slate-700">
                {label}: <strong>{weights[key].toFixed(2)}</strong>
              </label>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={weights[key]}
                onChange={(e) =>
                  setWeights((prev) => ({ ...prev, [key]: parseFloat(e.target.value) }))
                }
                className="w-full accent-blue-700"
              />
            </div>
          ))}
        </div>
      </div>

      {comparison ? (
        <div className="space-y-4">
          <div className="bg-slate-900 text-slate-100 rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="text-xs uppercase tracking-wider text-teal-400 font-semibold">
                Advisory Recommendation (Human Approval Required)
              </div>
              <div className="text-lg font-bold">{comparison.advisory_recommendation}</div>
              <p className="text-sm text-slate-300">{comparison.advisory_rationale}</p>
            </div>
            <div className="text-right font-mono text-xs bg-slate-800 border border-slate-700 rounded-lg px-4 py-3 space-y-1">
              <div className="text-teal-300 font-bold text-sm">
                Priority {comparison.priority_score.toFixed(2)}
              </div>
              <div>Blocking Impact: {comparison.blocking_impact_b.toFixed(2)}</div>
              <div>Scope Difference: {comparison.scope_divergence_d.toFixed(2)}</div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {comparison.alternatives.map((alt) => {
              const mappedChoice = optionKeyToReviewStatus(alt.option_key);
              const isSelected =
                mappedChoice !== null &&
                activeInterpretation?.review_status === mappedChoice;
              return (
                <div
                  key={alt.option_key}
                  className={`bg-white border rounded-xl p-5 flex flex-col justify-between space-y-3 ${
                    isSelected ? 'border-emerald-400 ring-1 ring-emerald-200' : 'border-slate-200'
                  }`}
                >
                  <div className="space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-sm text-slate-900">
                        {alt.option_key}
                      </span>
                      <span className="px-2.5 py-0.5 rounded bg-blue-50 text-blue-800 font-bold text-sm">
                        {alt.weighted_score.toFixed(2)} / 10
                      </span>
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <div className="text-xs font-medium text-slate-600">{alt.option_label}</div>
                      {isSelected && (
                        <span className="inline-flex items-center gap-1 text-[11px] font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                          <Check className="w-3 h-3" /> Selected
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-slate-700">{alt.trade_off_explanation}</p>
                    <div className="text-xs space-y-1 pt-2 border-t border-slate-100">
                      <div className="text-emerald-800">
                        <strong>Benefits:</strong> {alt.benefits.join('; ') || '—'}
                      </div>
                      <div className="text-red-800">
                        <strong>Risks:</strong> {alt.risks.join('; ') || '—'}
                      </div>
                    </div>
                  </div>
                  {mappedChoice && (
                    <button
                      type="button"
                      disabled={loading}
                      onClick={() => handleChooseOption(mappedChoice)}
                      className={`w-full inline-flex items-center justify-center gap-1.5 py-2 rounded-lg text-xs font-semibold disabled:opacity-60 ${
                        alt.option_key === 'Reading A'
                          ? 'bg-blue-700 text-white hover:bg-blue-800'
                          : alt.option_key === 'Reading B'
                            ? 'bg-teal-700 text-white hover:bg-teal-800'
                            : 'border border-slate-300 bg-white text-slate-800 hover:bg-slate-50'
                      }`}
                    >
                      {submittingChoice === mappedChoice && (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      )}
                      <span>
                        {isSelected ? `Keep ${alt.option_key}` : `Choose ${alt.option_key}`}
                      </span>
                    </button>
                  )}
                </div>
              );
            })}
          </div>

          <div className="bg-white border border-slate-200 rounded-xl p-4 flex flex-wrap items-end justify-between gap-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 flex-1 min-w-[260px]">
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                  Optional Reason
                </label>
                <input
                  type="text"
                  value={rationale}
                  onChange={(e) => setRationale(e.target.value)}
                  placeholder="Why you picked this option..."
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                  Decision Owner
                </label>
                <input
                  type="text"
                  value={owner}
                  onChange={(e) => setOwner(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                />
              </div>
            </div>
            <button
              type="button"
              disabled={loading}
              onClick={() => handleChooseOption('Unsure')}
              className="px-3.5 py-2 rounded-lg border border-amber-300 bg-amber-50 text-xs font-semibold text-amber-900 hover:bg-amber-100 disabled:opacity-60"
            >
              Ask Client First
            </button>
          </div>
        </div>
      ) : (
        <div className="bg-white border border-slate-200 rounded-xl p-6 text-sm text-slate-600">
          Generate Two Readings first to view trade-offs.
        </div>
      )}

      {/* Recorded Human Decision Log */}
      <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
        <h3 className="text-sm font-semibold text-slate-900">
          Recorded Human Decisions ({activeProject.decisions.length})
        </h3>
        {activeProject.decisions.length === 0 ? (
          <p className="text-sm text-slate-500">No decisions recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="py-2 px-3">ID</th>
                  <th className="py-2 px-3">Req</th>
                  <th className="py-2 px-3">Selected Option</th>
                  <th className="py-2 px-3">Rationale</th>
                  <th className="py-2 px-3">Owner</th>
                  <th className="py-2 px-3">Context</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {activeProject.decisions.map((d) => (
                  <tr key={d.decision_id}>
                    <td className="py-2 px-3 font-mono text-xs">{d.decision_id}</td>
                    <td className="py-2 px-3 font-mono text-xs font-semibold">{d.requirement_id}</td>
                    <td className="py-2 px-3 font-medium text-blue-800">{d.selected_option}</td>
                    <td className="py-2 px-3 text-slate-700">{d.rationale}</td>
                    <td className="py-2 px-3 text-slate-600">{d.owner}</td>
                    <td className="py-2 px-3 font-mono text-xs text-slate-600">
                      {d.context_version ? `v${d.context_version}` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Flow Navigation */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-200">
        <Link
          to={activeReqId ? `/readings?req=${activeReqId}` : '/readings'}
          className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          ← Back to Reading Cards
        </Link>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/updates"
            className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-800 hover:bg-slate-50"
          >
            Add Client Reply
          </Link>
          {nextUnclearReq ? (
            <Link
              to={`/readings?req=${nextUnclearReq.requirement_id}`}
              className="inline-flex items-center gap-2 px-5 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800"
            >
              <span>Next Unclear: {nextUnclearReq.requirement_id}</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
          ) : (
            <Link
              to="/brief"
              className="inline-flex items-center gap-2 px-5 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800"
            >
              <span>Next: Approved Brief</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
          )}
        </div>
      </div>
    </div>
  );
};
