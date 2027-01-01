import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Building2,
  Check,
  ChevronDown,
  ClipboardList,
  Copy,
  Download,
  FolderKanban,
  History,
  Loader2,
  Save,
} from 'lucide-react';
import { extractApiError, fetchApprovedBrief } from '../api/client';
import { useProjectStore } from '../context/ProjectContext';
import { BqsPanelCard } from '../components/MetricPanels';
import {
  ApprovalStatusBadge,
  EmptyProjectBanner,
  ErrorAlert,
  QuoteVerifiedBadge,
  RequirementStateBadge,
} from '../components/StatusBadges';
import type {
  ApprovalStatus,
  BriefResponse,
  InterpretationRecord,
  RequirementNode,
  RequirementState,
  SharedProjectContext,
} from '../types/briefready';
import { evaluateInterpretationContext } from '../utils/decisionContext';
import type { InterpretationContextStatus } from '../utils/decisionContext';

const KNOWN_REQUIREMENT_STATES: readonly RequirementState[] = [
  'Confirmed',
  'Unclear',
  'Missing',
  'Conflict',
];

const KNOWN_APPROVAL_STATUSES: readonly ApprovalStatus[] = [
  'Pending',
  'Approved',
  'Rejected',
  'NeedsClarification',
];

const isRequirementState = (value: string): value is RequirementState =>
  (KNOWN_REQUIREMENT_STATES as readonly string[]).includes(value);

const isApprovalStatus = (value: string): value is ApprovalStatus =>
  (KNOWN_APPROVAL_STATUSES as readonly string[]).includes(value);

const formatDecisionTime = (timestamp: string): string => {
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return timestamp;
  return date.toLocaleString();
};

interface UnresolvedItemView {
  key: string;
  itemId: string;
  title: string;
  state: string;
  reason: string;
  sourceQuote: string;
  approvalStatus: string | null;
  affectedRequirementIds: string[];
}

const buildUnresolvedItemViews = (
  questions: Array<Record<string, unknown>>,
  requirements: RequirementNode[],
  project: SharedProjectContext
): UnresolvedItemView[] => {
  const requirementById = new Map(requirements.map((r) => [r.requirement_id, r]));
  const conflictById = new Map(project.conflicts.map((c) => [c.conflict_id, c]));

  return questions.map((uq, index) => {
    const requirementId = typeof uq.requirement_id === 'string' ? uq.requirement_id : null;
    const conflictId = typeof uq.conflict_id === 'string' ? uq.conflict_id : null;
    const affectedRequirementIds = Array.isArray(uq.affected_requirement_ids)
      ? uq.affected_requirement_ids.filter((id): id is string => typeof id === 'string')
      : conflictId
        ? conflictById.get(conflictId)?.affected_requirement_ids ?? []
        : [];
    const linkedRequirement = requirementId
      ? requirementById.get(requirementId)
      : affectedRequirementIds.length > 0
        ? requirementById.get(affectedRequirementIds[0])
        : undefined;
    const affectedTitles = affectedRequirementIds
      .map((id) => requirementById.get(id)?.title)
      .filter((title): title is string => Boolean(title));
    const explicitTitle =
      typeof uq.title === 'string' && uq.title.trim().length > 0 ? uq.title : '';
    const title = explicitTitle || linkedRequirement?.title || affectedTitles.join(' · ');
    const quoteCandidates = [
      linkedRequirement?.source_quote,
      ...affectedRequirementIds.map((id) => requirementById.get(id)?.source_quote),
    ];
    const sourceQuote = quoteCandidates.find((quote): quote is string => Boolean(quote)) ?? '';

    return {
      key: `${requirementId ?? conflictId ?? 'unresolved'}-${index}`,
      itemId: requirementId ?? conflictId ?? 'Unresolved',
      title,
      state: typeof uq.state === 'string' && uq.state.length > 0 ? uq.state : 'Unresolved',
      reason: typeof uq.reason === 'string' ? uq.reason : '',
      sourceQuote,
      approvalStatus: typeof uq.approval_status === 'string' ? uq.approval_status : null,
      affectedRequirementIds,
    };
  });
};

type UnresolvedGroupKey =
  | 'Unclear'
  | 'Missing'
  | 'Conflict'
  | 'NeedsClarification'
  | 'PendingApproval'
  | 'Rejected'
  | 'Other';

const UNRESOLVED_GROUP_ORDER: readonly UnresolvedGroupKey[] = [
  'Unclear',
  'Missing',
  'Conflict',
  'NeedsClarification',
  'PendingApproval',
  'Rejected',
  'Other',
];

const getUnresolvedGroupKey = (item: {
  state: string;
  approvalStatus: string | null;
}): UnresolvedGroupKey => {
  if (item.state === 'Unclear') return 'Unclear';
  if (item.state === 'Missing') return 'Missing';
  if (item.state === 'Conflict') return 'Conflict';
  if (item.approvalStatus === 'NeedsClarification') return 'NeedsClarification';
  if (item.approvalStatus === 'Pending') return 'PendingApproval';
  if (item.approvalStatus === 'Rejected') return 'Rejected';
  return 'Other';
};

const unresolvedGroupMeta = (
  key: UnresolvedGroupKey
): { label: string; accent: string; dot: string } => {
  switch (key) {
    case 'Unclear':
      return { label: 'Unclear', accent: 'border-l-amber-400', dot: 'bg-amber-400' };
    case 'Missing':
      return { label: 'Missing', accent: 'border-l-slate-400', dot: 'bg-slate-400' };
    case 'Conflict':
      return { label: 'Conflict', accent: 'border-l-red-400', dot: 'bg-red-400' };
    case 'NeedsClarification':
      return {
        label: 'Needs Clarification',
        accent: 'border-l-teal-400',
        dot: 'bg-teal-400',
      };
    case 'PendingApproval':
      return { label: 'Pending Approval', accent: 'border-l-blue-400', dot: 'bg-blue-400' };
    case 'Rejected':
      return { label: 'Rejected', accent: 'border-l-rose-400', dot: 'bg-rose-400' };
    default:
      return { label: 'Other Pending', accent: 'border-l-slate-300', dot: 'bg-slate-300' };
  }
};

export const BriefPage: React.FC = () => {
  const { activeProject, upsertProject, loadSeedDemo } = useProjectStore();
  const [data, setData] = useState<BriefResponse | null>(null);
  const [overviewDraft, setOverviewDraft] = useState('');
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);

  useEffect(() => {
    if (!activeProject) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchApprovedBrief({ project_context: activeProject })
      .then((res) => {
        if (!cancelled) {
          setData(res);
          setOverviewDraft(res.brief.overview);
        }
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
  }, [activeProject]);

  if (!activeProject) {
    return <EmptyProjectBanner onLoadDemo={loadSeedDemo} />;
  }

  const handleSaveOverview = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await fetchApprovedBrief({
        project_context: activeProject,
        brief_overrides: { ...activeProject.brief_overrides, overview: overviewDraft },
      });
      upsertProject(res.project_context);
      setData(res);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  const approvedInterpretations = data?.brief.approved_interpretations ?? [];
  const recordedDecisions = data?.brief.decisions_and_rationale ?? [];
  const clarificationDecisions = recordedDecisions.filter((d) =>
    /unsure|clarification/i.test(d.selected_option)
  );
  const clarificationIds = new Set(clarificationDecisions.map((d) => d.decision_id));
  const nonClarificationDecisions = recordedDecisions.filter(
    (d) => !clarificationIds.has(d.decision_id)
  );
  const conflictDecisions = nonClarificationDecisions.filter(
    (d) => Boolean(d.conflict_id) || d.selected_option.startsWith('Conflict Resolution')
  );
  const conflictIds = new Set(conflictDecisions.map((d) => d.decision_id));
  const readingDecisions = nonClarificationDecisions.filter(
    (d) => !conflictIds.has(d.decision_id)
  );

  const readingWording = (interp: InterpretationRecord) => {
    if (interp.review_status === 'SelectedB') {
      return interp.reading_b.summary || interp.reading_b.interpretation_title;
    }
    if (interp.review_status === 'SelectedA') {
      return interp.reading_a.summary || interp.reading_a.interpretation_title;
    }
    return [
      interp.reading_a.summary || interp.reading_a.interpretation_title,
      interp.reading_b.summary || interp.reading_b.interpretation_title,
    ].join(' / ');
  };

  const readingTitle = (interp: InterpretationRecord) =>
    interp.review_status === 'SelectedB'
      ? interp.reading_b.interpretation_title
      : interp.reading_a.interpretation_title;

  const renderContextWarning = (
    interp: InterpretationRecord,
    contextStatus: InterpretationContextStatus,
    className = ''
  ) => {
    if (!contextStatus.stale) return null;
    const originalWording = readingWording(interp);
    return (
      <div
        role="status"
        className={`rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-xs text-amber-950 space-y-1 ${className}`}
      >
        <div>
          <strong>Stale context warning:</strong> {interp.requirement_id} ({readingTitle(interp)}) was
          approved under an earlier project context (current: v{activeProject.version}). The
          original interpretation and source quote are preserved and have not been rewritten or
          reconfirmed by the client.
        </div>
        {contextStatus.earlierDeadlineMentions.length > 0 && (
          <div>
            <strong>Earlier wording:</strong> references{' '}
            {contextStatus.earlierDeadlineMentions.join(', ')} timing
            {originalWording ? ` — ${originalWording}` : ''}.
          </div>
        )}
        {contextStatus.currentDeadlineContext.length > 0 && (
          <div>
            <strong>Current deadline:</strong>{' '}
            {contextStatus.currentDeadlineContext
              .map((d) => `${d.requirement_id} — ${d.description}`)
              .join('; ')}
            .
          </div>
        )}
        {contextStatus.earlierDeadlineMentions.length === 0 && originalWording && (
          <div>
            <strong>Original wording:</strong> {originalWording}
          </div>
        )}
      </div>
    );
  };

  const handleCopy = async () => {
    if (!data) return;
    await navigator.clipboard?.writeText(data.brief.markdown_document);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDownload = () => {
    if (!data) return;
    const blob = new Blob([data.brief.markdown_document], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${activeProject.project_id}-brief-v${data.brief.version}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const approvedCount = data?.brief.confirmed_requirements.length ?? 0;
  const unresolvedCount = data?.brief.unresolved_questions.length ?? 0;
  const totalRequirementCount = Math.max(activeProject.requirements.length, approvedCount);
  const approvalProgressPct =
    totalRequirementCount > 0 ? Math.round((approvedCount / totalRequirementCount) * 100) : 0;
  const requirementById = new Map(activeProject.requirements.map((r) => [r.requirement_id, r]));

  const unresolvedItems = data
    ? buildUnresolvedItemViews(
        data.brief.unresolved_questions,
        activeProject.requirements,
        activeProject
      )
    : [];
  const unresolvedGroups = UNRESOLVED_GROUP_ORDER.map((key) => ({
    key,
    items: unresolvedItems.filter((item) => getUnresolvedGroupKey(item) === key),
  }));

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="space-y-4 p-5 sm:p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0 space-y-1.5">
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">
                Approved Project Brief
              </h1>
              <p className="text-sm text-slate-600">
                Approved requirements and decisions only.
              </p>
            </div>
            {data && (
              <div className="flex flex-wrap items-center gap-2">
                <Link
                  to="/replay"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-sm transition-colors hover:border-slate-400 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
                >
                  <History className="w-3.5 h-3.5 text-slate-500" />
                  <span>Decision Replay</span>
                </Link>
                <button
                  type="button"
                  onClick={handleCopy}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 shadow-sm transition-colors hover:border-slate-400 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
                >
                  {copied ? (
                    <Check className="w-3.5 h-3.5 text-emerald-600" />
                  ) : (
                    <Copy className="w-3.5 h-3.5 text-slate-500" />
                  )}
                  <span aria-live="polite">{copied ? 'Copied' : 'Copy'}</span>
                </button>
                <button
                  type="button"
                  onClick={handleDownload}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Download (.md)</span>
                </button>
              </div>
            )}
          </div>

          {data && (
            <div className="space-y-3 border-t border-slate-100 pt-4">
              <div className="flex flex-wrap items-center gap-2 text-xs text-slate-600">
                <span className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2 py-1 font-medium text-slate-700 shadow-sm">
                  <FolderKanban className="w-3.5 h-3.5 shrink-0 text-slate-500" />
                  <span className="truncate">{data.brief.project_name}</span>
                </span>
                {data.brief.client_name && (
                  <span className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2 py-1 text-slate-600 shadow-sm">
                    <Building2 className="w-3.5 h-3.5 shrink-0 text-slate-500" />
                    <span className="truncate">{data.brief.client_name}</span>
                  </span>
                )}
                <span className="inline-flex items-center rounded-md border border-slate-200 bg-white px-2 py-1 font-mono text-[11px] font-semibold text-slate-700 shadow-sm">
                  v{data.brief.version}
                </span>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50/70 px-4 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
                    <span className="text-xs font-medium text-slate-600">Approval progress</span>
                    <span className="text-xs font-semibold text-slate-900 tabular-nums">
                      {approvedCount} of {totalRequirementCount} requirements approved ·{' '}
                      {approvalProgressPct}%
                    </span>
                  </div>
                  <div
                    className="h-2 w-full overflow-hidden rounded-full bg-slate-200"
                    role="progressbar"
                    aria-label="Approval progress"
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={approvalProgressPct}
                  >
                    <div
                      className="h-full rounded-full bg-blue-600"
                      style={{ width: `${approvalProgressPct}%` }}
                    />
                  </div>
                </div>
                <div className="flex items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50/60 px-4 py-3">
                  <div>
                    <div className="text-xs font-medium text-amber-900">
                      Unresolved requirements
                    </div>
                    <div className="text-[11px] text-amber-800/80">Outside confirmed scope</div>
                  </div>
                  <span className="text-2xl font-bold leading-none tracking-tight text-amber-800 tabular-nums">
                    {unresolvedCount}
                  </span>
                </div>
              </div>
            </div>
          )}
        </div>
      </section>

      <ErrorAlert error={error} />

      {loading && !data ? (
        <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600 shadow-sm">
          <Loader2 className="w-4 h-4 animate-spin" /> Generating approved project brief...
        </div>
      ) : (
        data && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            <div className="min-w-0 space-y-5 lg:col-span-2">
              <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h3 className="text-sm font-semibold text-slate-900">Project Overview</h3>
                    <p className="text-xs text-slate-500">
                      Version v{data.brief.version} scope summary
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={handleSaveOverview}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
                  >
                    <Save className="w-3.5 h-3.5" /> Save Overview
                  </button>
                </div>

                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                  <div className="min-w-0 rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                      Project
                    </div>
                    <div className="mt-0.5 break-words text-xs font-semibold text-slate-800">
                      {data.brief.project_name}
                    </div>
                  </div>
                  <div className="min-w-0 rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                      Client
                    </div>
                    <div className="mt-0.5 break-words text-xs font-semibold text-slate-800">
                      {data.brief.client_name || '—'}
                    </div>
                  </div>
                  <div className="min-w-0 rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                      Version
                    </div>
                    <div className="mt-0.5 text-xs font-semibold text-slate-800">
                      v{data.brief.version}
                    </div>
                  </div>
                  <div className="min-w-0 rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                      Human-approved requirements
                    </div>
                    <div className="mt-0.5 text-lg font-bold leading-none text-slate-900 tabular-nums">
                      {approvedCount}
                    </div>
                  </div>
                  <div className="min-w-0 rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2.5">
                    <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                      Unresolved questions
                    </div>
                    <div className="mt-0.5 text-lg font-bold leading-none text-amber-700 tabular-nums">
                      {unresolvedCount}
                    </div>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label
                    htmlFor="brief-overview-editor"
                    className="block text-xs font-medium text-slate-600"
                  >
                    Overview description
                  </label>
                  <textarea
                    id="brief-overview-editor"
                    rows={4}
                    value={overviewDraft}
                    onChange={(e) => setOverviewDraft(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm leading-relaxed text-slate-800 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                </div>
              </section>

              <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="text-sm font-semibold text-slate-900">
                  Confirmed &amp; Human-Approved Scope (
                  {data.brief.confirmed_requirements.length})
                </h3>
                <p className="text-xs text-slate-500">
                  Only requirements with explicit human approval appear here. Unresolved items are
                  tracked separately below.
                </p>
                {data.brief.confirmed_requirements.length === 0 ? (
                  <div className="space-y-3 rounded-lg border border-dashed border-slate-300 bg-slate-50/60 px-4 py-6 text-center">
                    <p className="text-sm font-medium text-slate-700">
                      No approved requirements yet
                    </p>
                    <p className="mx-auto max-w-md text-xs text-slate-500">
                      Requirements must be approved through the existing Two Readings or Scope Diff
                      &amp; Approval workflow before they appear in confirmed scope.
                    </p>
                    <div className="flex flex-wrap justify-center gap-2">
                      <Link
                        to="/readings"
                        className="inline-flex items-center rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50"
                      >
                        Two Readings
                      </Link>
                      <Link
                        to="/diff"
                        className="inline-flex items-center rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50"
                      >
                        Scope Diff &amp; Approval
                      </Link>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {data.brief.confirmed_requirements.map((r) => {
                      const approvedInterp = approvedInterpretations.find(
                        (interp) => interp.requirement_id === r.requirement_id
                      );
                      const contextStatus = approvedInterp
                        ? evaluateInterpretationContext(
                            approvedInterp,
                            activeProject.requirements,
                            activeProject.version,
                            activeProject.decisions
                          )
                        : null;
                      return (
                        <article
                          key={r.requirement_id}
                          className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
                        >
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div className="flex min-w-0 flex-wrap items-center gap-2">
                              <span className="font-mono text-xs font-bold text-blue-800">
                                {r.requirement_id}
                              </span>
                              <h4 className="break-words text-sm font-semibold text-slate-900">
                                {r.title}
                              </h4>
                            </div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">
                                {r.category}
                              </span>
                              <ApprovalStatusBadge status={r.approval_status} />
                            </div>
                          </div>

                          <p className="break-words text-sm leading-relaxed text-slate-700">
                            {r.description}
                          </p>

                          <div className="space-y-1.5 rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                                Original evidence quote
                              </span>
                              <QuoteVerifiedBadge verified={r.quote_verified} state={r.state} />
                            </div>
                            {r.source_quote ? (
                              <blockquote className="break-words text-xs text-slate-700">
                                &quot;{r.source_quote}&quot;
                              </blockquote>
                            ) : (
                              <p className="text-xs italic text-slate-500">
                                No source quote recorded.
                              </p>
                            )}
                          </div>

                          {r.depends_on.length > 0 && (
                            <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                              <span className="font-medium text-slate-600">Depends on:</span>
                              {r.depends_on.map((depId) => (
                                <span
                                  key={depId}
                                  title={requirementById.get(depId)?.title}
                                  className="inline-flex items-center rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-slate-700"
                                >
                                  {depId}
                                </span>
                              ))}
                            </div>
                          )}

                          {approvedInterp &&
                            contextStatus &&
                            renderContextWarning(approvedInterp, contextStatus)}
                        </article>
                      );
                    })}
                  </div>
                )}
              </section>

              {(data.brief.confirmed_requirements.length > 0 || data.brief.dependencies.length > 0) && (
                <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h3 className="text-sm font-semibold text-slate-900">Scope Breakdown</h3>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                    {(
                      [
                        ['Functional', data.brief.functional_requirements],
                        ['Non-Functional', data.brief.non_functional_requirements],
                        ['User Roles', data.brief.user_roles],
                        ['Constraints', data.brief.technical_constraints],
                        ['Deadlines & Deliverables', data.brief.deadlines_and_deliverables],
                      ] as const
                    )
                      .filter(([, list]) => list.length > 0)
                      .map(([label, list]) => (
                        <div key={label} className="rounded-lg border border-slate-200 bg-slate-50/60 p-3 space-y-1">
                          <div className="font-semibold text-slate-700">
                            {label} ({list.length})
                          </div>
                          <ul className="space-y-0.5 text-slate-600">
                            {list.map((item) => (
                              <li key={item.requirement_id}>
                                <span className="font-mono font-semibold text-slate-800">{item.requirement_id}</span>{' '}
                                {item.title}
                              </li>
                            ))}
                          </ul>
                        </div>
                      ))}
                  </div>
                  {data.brief.dependencies.length > 0 && (
                    <div className="pt-2 border-t border-slate-100 space-y-1 text-xs">
                      <div className="font-semibold text-slate-700">Dependencies</div>
                      <ul className="space-y-0.5 text-slate-600">
                        {data.brief.dependencies.map((dep) => (
                          <li key={dep.requirement_id}>
                            <span className="font-mono font-semibold text-slate-800">{dep.requirement_id}</span>{' '}
                            {dep.title} →{' '}
                            <span className="font-mono text-slate-800">{dep.depends_on.join(', ')}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </section>
              )}

              <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="flex items-center gap-2">
                  <ClipboardList className="w-4 h-4 text-blue-700" />
                  <h3 className="text-sm font-semibold text-slate-900">
                    Deliverables Checklist ({data.brief.deliverables_checklist.length})
                  </h3>
                </div>
                {data.brief.deliverables_checklist.length === 0 ? (
                  <p className="text-xs text-slate-500">No approved deliverables yet.</p>
                ) : (
                  <ul className="space-y-2">
                    {data.brief.deliverables_checklist.map((item) => (
                      <li key={item.requirement_id}>
                        <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-slate-200 px-3 py-2.5 text-sm transition-colors hover:bg-slate-50">
                          <input
                            type="checkbox"
                            defaultChecked={false}
                            className="mt-0.5 h-4 w-4 rounded border-slate-300 accent-blue-600"
                          />
                          <span className="min-w-0 flex-1 space-y-0.5">
                            <span className="flex flex-wrap items-center gap-2">
                              <span className="font-mono text-xs font-semibold text-blue-800">
                                {item.requirement_id}
                              </span>
                              <span className="font-medium text-slate-800">{item.title}</span>
                            </span>
                            <span className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                              <span className="rounded bg-slate-100 px-1.5 py-0.5 font-medium text-slate-600">
                                {item.category}
                              </span>
                              <span>v{item.version}</span>
                            </span>
                          </span>
                        </label>
                      </li>
                    ))}
                  </ul>
                )}
              </section>

              <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <div className="space-y-1">
                  <h3 className="text-sm font-semibold text-slate-900">
                    Open Questions — Not Yet Approved ({unresolvedItems.length})
                  </h3>
                  <p className="text-xs text-slate-500">
                    These items are outside confirmed scope and must be clarified or approved before
                    development.
                  </p>
                </div>
                {unresolvedItems.length === 0 ? (
                  <p className="text-xs text-slate-500">
                    No open questions — every requirement is approved and no conflicts are open.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {unresolvedGroups.map((group) => {
                      if (group.items.length === 0) return null;
                      const meta = unresolvedGroupMeta(group.key);
                      return (
                        <div
                          key={group.key}
                          className={`space-y-2 rounded-lg border border-l-4 border-slate-200 bg-slate-50/40 p-3 ${meta.accent}`}
                        >
                          <div className="flex items-center gap-2">
                            <span
                              className={`h-2 w-2 rounded-full ${meta.dot}`}
                              aria-hidden="true"
                            />
                            <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                              {meta.label} ({group.items.length})
                            </h4>
                          </div>
                          <ul className="space-y-2">
                            {group.items.map((item) => (
                              <li key={item.key} className="rounded-md border border-slate-200 bg-white">
                                <details className="group">
                                  <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2 rounded-md px-3 py-2.5 text-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500">
                                    <span className="flex min-w-0 flex-wrap items-center gap-2">
                                      <span className="font-mono text-[11px] font-bold text-blue-800">
                                        {item.itemId}
                                      </span>
                                      {item.title && (
                                        <span className="break-words font-medium text-slate-800">
                                          {item.title}
                                        </span>
                                      )}
                                    </span>
                                    <span className="flex shrink-0 flex-wrap items-center justify-end gap-2">
                                      {isRequirementState(item.state) ? (
                                        <RequirementStateBadge state={item.state} />
                                      ) : (
                                        <span className="inline-flex items-center rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                                          {item.state}
                                        </span>
                                      )}
                                      {item.approvalStatus &&
                                        (isApprovalStatus(item.approvalStatus) ? (
                                          <ApprovalStatusBadge status={item.approvalStatus} />
                                        ) : (
                                          <span className="inline-flex items-center rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                                            {item.approvalStatus}
                                          </span>
                                        ))}
                                      <ChevronDown
                                        className="h-3.5 w-3.5 text-slate-400 group-open:rotate-180"
                                        aria-hidden="true"
                                      />
                                    </span>
                                  </summary>
                                  <div className="space-y-2 border-t border-slate-100 px-3 py-2.5 text-xs text-slate-600">
                                    {item.reason && (
                                      <p className="break-words text-slate-700">
                                        <span className="font-semibold text-slate-800">
                                          Reason:{' '}
                                        </span>
                                        {item.reason}
                                      </p>
                                    )}
                                    {item.affectedRequirementIds.length > 0 && (
                                      <p className="break-words text-[11px] text-slate-500">
                                        <span className="font-medium text-slate-600">
                                          Affected requirements:{' '}
                                        </span>
                                        {item.affectedRequirementIds.join(', ')}
                                      </p>
                                    )}
                                    {item.sourceQuote && (
                                      <div className="rounded-md border-l-2 border-slate-200 bg-slate-50 px-2.5 py-2">
                                        <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                                          Original evidence quote
                                        </div>
                                        <p className="break-words text-slate-600">
                                          &quot;{item.sourceQuote}&quot;
                                        </p>
                                      </div>
                                    )}
                                    {item.approvalStatus && (
                                      <p className="text-[11px] text-slate-500">
                                        Approval status: {item.approvalStatus}
                                      </p>
                                    )}
                                  </div>
                                </details>
                              </li>
                            ))}
                          </ul>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            </div>

            <div className="min-w-0 space-y-5">
              <BqsPanelCard bqs={data.bqs} />
              <section className="space-y-5 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    Approved Interpretations &amp; Recorded Decisions
                  </h3>
                  <p className="text-xs text-slate-500">
                    Human decisions, owners, and timestamps are preserved as recorded.
                  </p>
                </div>

                <div className="space-y-2.5">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Approved Interpretations ({approvedInterpretations.length})
                  </h4>
                  {approvedInterpretations.length === 0 ? (
                    <p className="text-xs text-slate-500">No approved interpretations yet.</p>
                  ) : (
                    approvedInterpretations.map((interp) => {
                      const contextStatus = evaluateInterpretationContext(
                        interp,
                        activeProject.requirements,
                        activeProject.version,
                        activeProject.decisions
                      );
                      const selectedReadings =
                        interp.review_status === 'SelectedA'
                          ? ([['Reading A', interp.reading_a]] as const)
                          : interp.review_status === 'SelectedB'
                            ? ([['Reading B', interp.reading_b]] as const)
                            : ([
                                ['Reading A', interp.reading_a],
                                ['Reading B', interp.reading_b],
                              ] as const);
                      return (
                        <div
                          key={interp.interpretation_id}
                          className="space-y-1.5 rounded-lg border border-slate-200 p-3 text-xs"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-xs font-bold text-blue-800">
                              {interp.requirement_id}
                            </span>
                            <span className="font-semibold text-slate-900">
                              {interp.reading_a.interpretation_title}
                            </span>
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-600">
                              {interp.review_status}
                            </span>
                          </div>
                          {selectedReadings.map(([label, reading]) => (
                            <div key={label} className="break-words text-slate-700">
                              <strong>{label} (original wording preserved):</strong>{' '}
                              {reading.summary || reading.interpretation_title}
                            </div>
                          ))}
                          {renderContextWarning(interp, contextStatus)}
                        </div>
                      );
                    })
                  )}
                </div>

                <div className="space-y-2.5 border-t border-slate-100 pt-4">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Approved Reading Decisions ({readingDecisions.length})
                  </h4>
                  {readingDecisions.length === 0 ? (
                    <p className="text-xs text-slate-500">
                      No approved reading decisions recorded.
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {readingDecisions.map((d) => (
                        <div
                          key={d.decision_id}
                          className="space-y-1.5 rounded-lg border border-slate-200 p-3 text-xs"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-[11px] font-bold text-blue-800">
                              {d.requirement_id}
                            </span>
                            <span className="font-medium text-slate-800">{d.selected_option}</span>
                            {d.context_version ? (
                              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
                                context v{d.context_version}
                              </span>
                            ) : null}
                          </div>
                          <p className="break-words text-slate-700">{d.rationale}</p>
                          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-500">
                            <span>Owner: {d.owner}</span>
                            <span>{formatDecisionTime(d.timestamp)}</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {conflictDecisions.length > 0 && (
                  <div className="space-y-2.5 border-t border-slate-100 pt-4">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                      Conflict Resolution Decisions ({conflictDecisions.length})
                    </h4>
                    <div className="space-y-2">
                      {conflictDecisions.map((d) => (
                        <div
                          key={d.decision_id}
                          className="space-y-1.5 rounded-lg border border-slate-200 p-3 text-xs"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-[11px] font-bold text-blue-800">
                              {d.conflict_id || d.requirement_id}
                            </span>
                            <span className="font-medium text-slate-800">
                              {d.resolution_choice || d.selected_option}
                            </span>
                            {d.context_version ? (
                              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
                                context v{d.context_version}
                              </span>
                            ) : null}
                          </div>
                          <p className="break-words text-slate-700">{d.rationale}</p>
                          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-500">
                            <span>Owner: {d.owner}</span>
                            <span>{formatDecisionTime(d.timestamp)}</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="space-y-2.5 rounded-lg border border-amber-200 bg-amber-50/60 p-3">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-amber-900">
                    Clarification Requests — Not Approved Interpretations (
                    {clarificationDecisions.length})
                  </h4>
                  <p className="text-[11px] text-amber-900">
                    Pending client answer — not approved scope.
                  </p>
                  {clarificationDecisions.length === 0 ? (
                    <p className="text-xs text-amber-900/80">
                      No clarification requests recorded.
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {clarificationDecisions.map((d) => (
                        <div
                          key={d.decision_id}
                          className="space-y-1.5 rounded-lg border border-amber-200/80 bg-white/80 p-3 text-xs"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-[11px] font-bold text-amber-900">
                              {d.requirement_id}
                            </span>
                            <span className="inline-flex items-center rounded-md border border-amber-200 bg-amber-50 px-1.5 py-0.5 font-semibold text-amber-900">
                              {d.selected_option}
                            </span>
                          </div>
                          <p className="break-words text-amber-950">{d.rationale}</p>
                          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-amber-900/75">
                            <span>Owner: {d.owner}</span>
                            <span>{formatDecisionTime(d.timestamp)}</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </section>
            </div>
          </div>
        )
      )}
    </div>
  );
};
