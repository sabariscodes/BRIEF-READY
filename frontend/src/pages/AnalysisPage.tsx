import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, CheckCircle2, Loader2, ShieldAlert, ShieldCheck, Split } from 'lucide-react';
import { extractApiError, validateContext } from '../api/client';
import { useProjectStore } from '../context/ProjectContext';
import {
  ApprovalStatusBadge,
  EmptyProjectBanner,
  ErrorAlert,
  QuoteVerifiedBadge,
  RequirementStateBadge,
} from '../components/StatusBadges';
import type { RequirementState, ValidationIssue } from '../types/briefready';

export const AnalysisPage: React.FC = () => {
  const { activeProject, upsertProject, loadSeedDemo } = useProjectStore();
  const [filter, setFilter] = useState<'ALL' | RequirementState>('ALL');
  const [loading, setLoading] = useState(false);
  const [issues, setIssues] = useState<ValidationIssue[]>([]);
  const [validResult, setValidResult] = useState<boolean | null>(null);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);

  if (!activeProject) {
    return <EmptyProjectBanner onLoadDemo={loadSeedDemo} />;
  }

  const filtered =
    filter === 'ALL'
      ? activeProject.requirements
      : activeProject.requirements.filter((r) => r.state === filter);

  const firstUnclear = activeProject.requirements.find((r) => r.state === 'Unclear');
  const nextReadingsPath = firstUnclear
    ? `/readings?req=${firstUnclear.requirement_id}`
    : '/readings';

  const handleValidate = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await validateContext(activeProject);
      upsertProject(res.project_context);
      setIssues(res.issues);
      setValidResult(res.valid);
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
          <h1 className="text-2xl font-bold text-slate-900">Requirements &amp; Quote Checks</h1>
          <p className="text-sm text-slate-600">
            Verify requirement clarity and source quotes before approval.
          </p>
        </div>
        <button
          type="button"
          onClick={handleValidate}
          disabled={loading}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-700 text-white text-sm font-semibold hover:bg-teal-800 disabled:opacity-60"
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <ShieldCheck className="w-4 h-4" />}
          <span>Check Quotes &amp; Links</span>
        </button>
      </div>

      <ErrorAlert error={error} />

      {validResult !== null && (
        <div
          className={`rounded-lg border p-4 text-sm ${
            issues.length === 0
              ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
              : 'bg-amber-50 border-amber-200 text-amber-900'
          }`}
        >
          <div className="font-semibold flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" />
            <span>
              {validResult ? 'All checks passed' : 'Issues found'} ({issues.length} issue(s))
            </span>
          </div>
          {issues.length > 0 && (
            <ul className="mt-2 list-disc pl-5 text-xs space-y-1">
              {issues.map((iss, idx) => (
                <li key={idx}>
                  <strong>[{iss.code}]</strong> {iss.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Compact State Legend */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
        <span><strong className="text-emerald-700">Confirmed:</strong> clear</span>
        <span><strong className="text-amber-700">Unclear:</strong> vague</span>
        <span><strong className="text-slate-800">Missing:</strong> left out</span>
        <span><strong className="text-red-700">Conflict:</strong> clashes</span>
      </div>

      {/* Filter Tabs */}
      <div className="flex flex-wrap gap-2">
        {(['ALL', 'Confirmed', 'Unclear', 'Missing', 'Conflict'] as const).map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setFilter(tab)}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
              filter === tab
                ? 'bg-slate-900 text-white border-slate-900'
                : 'bg-white text-slate-700 border-slate-300 hover:bg-slate-50'
            }`}
          >
            {tab} (
            {tab === 'ALL'
              ? activeProject.requirements.length
              : activeProject.requirements.filter((r) => r.state === tab).length}
            )
          </button>
        ))}
      </div>

      {/* Requirement Cards */}
      <div className="space-y-3">
        {filtered.map((req) => (
          <div
            key={req.requirement_id}
            className="bg-white border border-slate-200 rounded-xl p-5 space-y-3"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-slate-900 text-white">
                    {req.requirement_id}
                  </span>
                  <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    {req.category}
                  </span>
                  <span className="text-xs font-mono text-slate-500">v{req.version}</span>
                  <RequirementStateBadge state={req.state} />
                  <ApprovalStatusBadge status={req.approval_status} />
                  <QuoteVerifiedBadge verified={req.quote_verified} state={req.state} />
                </div>
                <h3 className="text-base font-semibold text-slate-900">{req.title}</h3>
              </div>

              {req.state === 'Conflict' ? (
                <Link
                  to="/conflicts"
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-red-700 text-white text-xs font-semibold hover:bg-red-800"
                >
                  <ShieldAlert className="w-3.5 h-3.5" />
                  <span>Resolve Conflict</span>
                </Link>
              ) : req.state === 'Unclear' || req.ambiguous_terms.length > 0 ? (
                <Link
                  to={`/readings?req=${req.requirement_id}`}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-700 text-white text-xs font-semibold hover:bg-blue-800"
                >
                  <Split className="w-3.5 h-3.5" />
                  <span>Open Two Readings</span>
                </Link>
              ) : req.state === 'Missing' ? (
                <Link
                  to={`/readings?req=${req.requirement_id}`}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white text-slate-700 text-xs font-semibold hover:bg-slate-50"
                >
                  <Split className="w-3.5 h-3.5" />
                  <span>Compare Options</span>
                </Link>
              ) : null}
            </div>

            <p className="text-sm text-slate-700">{req.description}</p>

            {req.additional_evidence && req.additional_evidence.length > 0 && (
              <div className="rounded-lg border border-teal-200 bg-teal-50/60 p-3 text-xs space-y-1.5">
                <div className="font-semibold text-teal-900">
                  Additional Evidence ({req.additional_evidence.length})
                </div>
                <ul className="space-y-1">
                  {req.additional_evidence.map((quote, idx) => (
                    <li key={idx} className="italic text-slate-800">
                      &quot;{quote}&quot;
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs bg-slate-50 border border-slate-200 rounded-lg p-3">
              <div>
                <span className="font-semibold text-slate-600">Quote: </span>
                <span className="italic text-slate-800">
                  {req.source_quote ? `"${req.source_quote}"` : 'Not mentioned'}
                </span>
                {req.verification_note && (
                  <p
                    className={`mt-1 font-medium ${
                      req.state === 'Missing'
                        ? 'text-slate-600'
                        : req.quote_verified
                          ? 'text-amber-800'
                          : 'text-red-700'
                    }`}
                  >
                    {req.verification_note}
                  </p>
                )}
              </div>
              <div className="space-y-1">
                <div>
                  <span className="font-semibold text-slate-600">Depends On: </span>
                  <span className="font-mono text-slate-800">
                    {req.depends_on.length > 0 ? req.depends_on.join(', ') : '—'}
                  </span>
                </div>
                <div>
                  <span className="font-semibold text-slate-600">Vague Terms: </span>
                  <span className="text-slate-800">
                    {req.ambiguous_terms.length > 0 ? req.ambiguous_terms.join(', ') : '—'}
                  </span>
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Flow Navigation */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-200">
        <Link
          to="/intake"
          className="px-4 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          ← Add More Client Notes
        </Link>
        <Link
          to={nextReadingsPath}
          className="inline-flex items-center gap-2 px-5 py-2 rounded-lg bg-blue-700 text-white text-sm font-semibold hover:bg-blue-800"
        >
          <span>Next: Compare Two Readings</span>
          <ArrowRight className="w-4 h-4" />
        </Link>
      </div>
    </div>
  );
};
