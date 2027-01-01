import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ArrowRight, Loader2, Scale } from 'lucide-react';
import { extractApiError, runReadingsEndpoint } from '../api/client';
import { useProjectStore } from '../context/ProjectContext';
import { EmptyProjectBanner, ErrorAlert } from '../components/StatusBadges';
import type { DecisionWeights } from '../types/briefready';
import { evaluateInterpretationContext } from '../utils/decisionContext';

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
  const [error, setError] = useState<{ code: string; message: string } | null>(null);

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

  const handleRecalculate = async () => {
    if (!activeReqId) return;
    setError(null);
    setLoading(true);
    try {
      const res = await runReadingsEndpoint({
        project_context: activeProject,
        requirement_id: activeReqId,
        action: 'evaluate',
        weights,
      });
      upsertProject(res.project_context);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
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
          <div className="flex items-center gap-3">
            <select
              value={activeReqId}
              onChange={(e) => setSelectedReqId(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              {interps.map((i) => (
                <option key={i.interpretation_id} value={i.requirement_id}>
                  {i.requirement_id} — P={i.scope_strip.priority_score_p.toFixed(2)}
                </option>
              ))}
            </select>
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
            {comparison.alternatives.map((alt) => (
              <div key={alt.option_key} className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-sm text-slate-900">{alt.option_key}</span>
                  <span className="px-2.5 py-0.5 rounded bg-blue-50 text-blue-800 font-bold text-sm">
                    {alt.weighted_score.toFixed(2)} / 10
                  </span>
                </div>
                <div className="text-xs font-medium text-slate-600">{alt.option_label}</div>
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
            ))}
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
        <Link
          to="/updates"
          className="inline-flex items-center gap-2 px-5 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800"
        >
          <span>Next: Client Reply</span>
          <ArrowRight className="w-4 h-4" />
        </Link>
      </div>
    </div>
  );
};
