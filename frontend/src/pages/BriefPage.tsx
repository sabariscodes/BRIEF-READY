import React, { useEffect, useState } from 'react';
import { Copy, Download, FileCheck2, Loader2, Save } from 'lucide-react';
import { extractApiError, fetchApprovedBrief } from '../api/client';
import { useProjectStore } from '../context/ProjectContext';
import { BqsPanelCard } from '../components/MetricPanels';
import { EmptyProjectBanner, ErrorAlert } from '../components/StatusBadges';
import type { BriefResponse, InterpretationRecord } from '../types/briefready';
import { evaluateInterpretationContext } from '../utils/decisionContext';
import type { InterpretationContextStatus } from '../utils/decisionContext';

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
          <strong>Stale context warning:</strong> Approved interpretation for{' '}
          {interp.requirement_id} ({readingTitle(interp)}) was approved under an earlier project
          context; current project is v{activeProject.version}. It has not been rewritten or
          reconfirmed by the client.
        </div>
        {contextStatus.earlierDeadlineMentions.length > 0 && (
          <div>
            <strong>Earlier decision context (preserved):</strong> original approved interpretation
            references {contextStatus.earlierDeadlineMentions.join(', ')} timing
            {originalWording ? ` — ${originalWording}` : ''}.
          </div>
        )}
        {contextStatus.currentDeadlineContext.length > 0 && (
          <div>
            <strong>Current approved deadline context:</strong>{' '}
            {contextStatus.currentDeadlineContext
              .map((d) => `${d.requirement_id} — ${d.description}`)
              .join('; ')}
            . The earlier decision context and current approved deadline are distinct; the earlier
            wording is preserved.
          </div>
        )}
        {contextStatus.earlierDeadlineMentions.length === 0 && originalWording && (
          <div>
            <strong>Original approved interpretation wording (preserved):</strong>{' '}
            {originalWording}
          </div>
        )}
        <div>
          The original interpretation and source quote are preserved and not rewritten or
          reconfirmed by the client.
        </div>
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

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            Approved Project Brief &amp; Deliverables Checklist
          </h1>
          <p className="text-sm text-slate-600">
            Generated strictly from human-approved project context. Unapproved interpretations and
            unresolved items stay strictly isolated.
          </p>
        </div>
        {data && (
          <div className="flex gap-2">
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-800 hover:bg-slate-50"
            >
              <Copy className="w-3.5 h-3.5" />
              <span>{copied ? 'Copied Markdown' : 'Copy Markdown'}</span>
            </button>
            <button
              type="button"
              onClick={handleDownload}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-700 text-white text-xs font-semibold hover:bg-blue-800"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Export .md</span>
            </button>
          </div>
        )}
      </div>

      <ErrorAlert error={error} />

      {loading && !data ? (
        <div className="bg-white border border-slate-200 rounded-xl p-6 flex items-center gap-2 text-sm text-slate-600">
          <Loader2 className="w-4 h-4 animate-spin" /> Generating approved project brief...
        </div>
      ) : (
        data && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 space-y-5">
              {/* Editable Overview */}
              <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                    <FileCheck2 className="w-4 h-4 text-blue-700" />
                    <span>Editable Project Overview (v{data.brief.version})</span>
                  </h3>
                  <button
                    type="button"
                    onClick={handleSaveOverview}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800"
                  >
                    <Save className="w-3.5 h-3.5" /> Save Overview
                  </button>
                </div>
                <textarea
                  rows={3}
                  value={overviewDraft}
                  onChange={(e) => setOverviewDraft(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              {/* Confirmed & Approved Scope */}
              <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
                <h3 className="text-sm font-semibold text-slate-900">
                  Confirmed &amp; Human-Approved Scope ({data.brief.confirmed_requirements.length})
                </h3>
                {data.brief.confirmed_requirements.length === 0 ? (
                  <p className="text-sm text-slate-500">
                    No requirements have been approved yet. Use Two Readings or Scope Diff &amp;
                    Approval Gate to approve items.
                  </p>
                ) : (
                  <div className="space-y-2.5">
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
                        <div
                          key={r.requirement_id}
                          className="rounded-lg border border-slate-200 p-3 text-sm"
                        >
                          <div className="flex items-center gap-2 mb-1">
                            <span className="font-mono text-xs font-bold text-blue-800">
                              {r.requirement_id}
                            </span>
                            <span className="text-xs px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                              {r.category}
                            </span>
                            <span className="font-semibold text-slate-900">{r.title}</span>
                          </div>
                          <p className="text-xs text-slate-700">{r.description}</p>
                          <div className="text-[11px] text-slate-500 mt-1">
                            Source quote: "{r.source_quote}" • Verified:{' '}
                            {r.quote_verified ? 'Yes' : 'No'}
                          </div>
                          {approvedInterp &&
                            contextStatus &&
                            renderContextWarning(approvedInterp, contextStatus, 'mt-2')}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Deliverables Checklist */}
              <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
                <h3 className="text-sm font-semibold text-slate-900">
                  Actionable Deliverables Checklist ({data.brief.deliverables_checklist.length})
                </h3>
                {data.brief.deliverables_checklist.length === 0 ? (
                  <p className="text-xs text-slate-500">No approved deliverables yet.</p>
                ) : (
                  <ul className="space-y-2 text-sm">
                    {data.brief.deliverables_checklist.map((item) => (
                      <li key={item.requirement_id} className="flex items-center gap-2 text-slate-800">
                        <input type="checkbox" defaultChecked={false} className="rounded border-slate-300" />
                        <span className="font-mono text-xs font-semibold">{item.requirement_id}</span>
                        <span>{item.title}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {/* Unresolved Questions Strictly Separated */}
              <div className="bg-amber-50/70 border border-amber-200 rounded-xl p-5 space-y-2">
                <h3 className="text-sm font-semibold text-amber-900">
                  Unresolved Questions &amp; Excluded Scope ({data.brief.unresolved_questions.length})
                </h3>
                <p className="text-xs text-amber-800">
                  These items are NOT confirmed scope and must be clarified or approved before
                  development.
                </p>
                <ul className="list-disc pl-5 text-xs text-amber-900 space-y-1">
                  {data.brief.unresolved_questions.map((uq, i) => (
                    <li key={i}>
                      <strong>{String(uq.requirement_id || uq.conflict_id)}</strong> [{String(uq.state)}]:{' '}
                      {String(uq.reason)}
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            <div className="space-y-5">
              <BqsPanelCard bqs={data.bqs} />
              <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-4">
                <h3 className="text-sm font-semibold text-slate-900">
                  Approved Interpretations &amp; Recorded Decisions
                </h3>

                <div className="space-y-2">
                  <h4 className="text-xs font-semibold uppercase text-slate-500">
                    Approved Interpretations ({approvedInterpretations.length})
                  </h4>
                  {approvedInterpretations.length === 0 ? (
                    <p className="text-xs text-slate-500">
                      No approved interpretations yet.
                    </p>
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
                          className="rounded-lg border border-slate-200 p-3 text-xs space-y-1.5"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-xs font-bold text-blue-800">
                              {interp.requirement_id}
                            </span>
                            <span className="font-semibold text-slate-900">
                              {interp.reading_a.interpretation_title}
                            </span>
                            <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[11px]">
                              {interp.review_status}
                            </span>
                          </div>
                          {selectedReadings.map(([label, reading]) => (
                            <div key={label} className="text-slate-700">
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

                <div className="space-y-2">
                  <h4 className="text-xs font-semibold uppercase text-slate-500">
                    Approved Reading Decisions ({readingDecisions.length})
                  </h4>
                  {readingDecisions.length === 0 ? (
                    <p className="text-xs text-slate-500">
                      No approved reading decisions recorded.
                    </p>
                  ) : (
                    <ul className="space-y-2 text-xs text-slate-700">
                      {readingDecisions.map((d) => (
                        <li key={d.decision_id} className="border-t border-slate-100 pt-2">
                          <strong>{d.requirement_id}:</strong> {d.selected_option} — {d.rationale}{' '}
                          <span className="text-slate-500">
                            (Owner: {d.owner}
                            {d.context_version ? `, context v${d.context_version}` : ''})
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {conflictDecisions.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-xs font-semibold uppercase text-slate-500">
                      Conflict Resolution Decisions ({conflictDecisions.length})
                    </h4>
                    <ul className="space-y-2 text-xs text-slate-700">
                      {conflictDecisions.map((d) => (
                        <li key={d.decision_id} className="border-t border-slate-100 pt-2">
                          <strong>{d.conflict_id || d.requirement_id}:</strong>{' '}
                          {d.resolution_choice || d.selected_option} — {d.rationale}{' '}
                          <span className="text-slate-500">
                            (Owner: {d.owner}
                            {d.context_version ? `, context v${d.context_version}` : ''})
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="rounded-lg border border-amber-200 bg-amber-50/60 p-3 space-y-2">
                  <h4 className="text-xs font-semibold uppercase text-amber-900">
                    Clarification Requests — Not Approved Interpretations (
                    {clarificationDecisions.length})
                  </h4>
                  <p className="text-[11px] text-amber-900">
                    Recorded clarification requests are preserved as historical human decisions.
                    They do not approve scope, do not count as approved interpretations, and do not
                    imply client reconfirmation.
                  </p>
                  {clarificationDecisions.length === 0 ? (
                    <p className="text-xs text-amber-900/80">
                      No clarification requests recorded.
                    </p>
                  ) : (
                    <ul className="space-y-2 text-xs text-amber-950">
                      {clarificationDecisions.map((d) => (
                        <li key={d.decision_id} className="border-t border-amber-200/70 pt-2">
                          <strong>{d.requirement_id}:</strong> {d.selected_option} — {d.rationale}{' '}
                          <span className="text-amber-900/80">
                            (Owner: {d.owner}, {new Date(d.timestamp).toLocaleString()})
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          </div>
        )
      )}
    </div>
  );
};
