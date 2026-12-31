import React from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FilePlus2,
  HelpCircle,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import { useProjectStore } from '../context/ProjectContext';
import { AssumptionMeterCard, BqsPanelCard } from '../components/MetricPanels';
import { EmptyProjectBanner } from '../components/StatusBadges';

export const DashboardPage: React.FC = () => {
  const { activeProject, bqs, assumptionMeter, loadSeedDemo } = useProjectStore();

  const reqs = activeProject?.requirements ?? [];
  const confirmed = reqs.filter((r) => r.state === 'Confirmed').length;
  const unclear = reqs.filter((r) => r.state === 'Unclear').length;
  const missing = reqs.filter((r) => r.state === 'Missing').length;
  const activeConflicts =
    activeProject?.conflicts.filter((c) => c.status === 'Open').length ?? 0;
  const pendingDecisions = reqs.filter((r) => r.approval_status !== 'Approved').length;

  const statCards = [
    { label: 'Total Requirements', value: reqs.length, tone: 'text-slate-900', sub: 'Extracted nodes' },
    { label: 'Confirmed', value: confirmed, tone: 'text-emerald-700', sub: 'Explicitly stated', icon: <CheckCircle2 className="w-4 h-4 text-emerald-600" /> },
    { label: 'Unclear', value: unclear, tone: 'text-amber-700', sub: 'Needs Two Readings', icon: <HelpCircle className="w-4 h-4 text-amber-600" /> },
    { label: 'Missing', value: missing, tone: 'text-slate-700', sub: 'Omitted by client', icon: <AlertTriangle className="w-4 h-4 text-slate-600" /> },
    { label: 'Active Conflicts', value: activeConflicts, tone: 'text-red-700', sub: 'Held in Conflict Card', icon: <ShieldAlert className="w-4 h-4 text-red-600" /> },
    { label: 'Pending Decisions', value: pendingDecisions, tone: 'text-blue-700', sub: 'Awaiting human gate' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Project Decision Dashboard</h1>
          <p className="text-sm text-slate-600">
            See where you and your client could disagree before development begins.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => loadSeedDemo()}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <Sparkles className="w-4 h-4 text-amber-600" />
            Load Seed Demo Project
          </button>
          <Link
            to="/intake"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-700 text-white text-sm font-medium hover:bg-blue-800"
          >
            <FilePlus2 className="w-4 h-4" />
            New Client Request
          </Link>
        </div>
      </div>

      {!activeProject ? (
        <EmptyProjectBanner onLoadDemo={loadSeedDemo} />
      ) : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
            {statCards.map((st) => (
              <div
                key={st.label}
                className="bg-white border border-slate-200 rounded-xl p-4 space-y-1"
              >
                <div className="flex items-center justify-between text-xs font-medium text-slate-500">
                  <span>{st.label}</span>
                  {st.icon}
                </div>
                <div className={`text-2xl font-bold ${st.tone}`}>{st.value}</div>
                <div className="text-[11px] text-slate-500">{st.sub}</div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <AssumptionMeterCard meter={assumptionMeter} />
            <BqsPanelCard bqs={bqs} />
          </div>

          {/* Workflow Next-Step Cards & Recent Activity */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
              <h3 className="text-sm font-semibold text-slate-900">Decision Loop Actions</h3>
              <div className="space-y-2 text-sm">
                <Link
                  to="/analysis"
                  className="flex items-center justify-between p-2.5 rounded-lg border border-slate-200 hover:bg-slate-50"
                >
                  <span>1. Inspect Quote Verification &amp; Graph</span>
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </Link>
                <Link
                  to="/readings"
                  className="flex items-center justify-between p-2.5 rounded-lg border border-slate-200 hover:bg-slate-50"
                >
                  <span>2. Compare Two Readings &amp; Scope Strips</span>
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </Link>
                <Link
                  to="/updates"
                  className="flex items-center justify-between p-2.5 rounded-lg border border-slate-200 hover:bg-slate-50"
                >
                  <span>3. Reconcile Follow-Up Client Reply</span>
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </Link>
                <Link
                  to="/diff"
                  className="flex items-center justify-between p-2.5 rounded-lg border border-slate-200 hover:bg-slate-50"
                >
                  <span>4. Review Scope Diff &amp; Approve Merge</span>
                  <ArrowRight className="w-4 h-4 text-slate-400" />
                </Link>
              </div>
            </div>

            <div className="lg:col-span-2 bg-white border border-slate-200 rounded-xl p-5 space-y-3">
              <h3 className="text-sm font-semibold text-slate-900">Recent Project Activity</h3>
              {activeProject.activity_log.length === 0 ? (
                <p className="text-sm text-slate-500">No activity recorded yet.</p>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {[...activeProject.activity_log]
                    .reverse()
                    .slice(0, 8)
                    .map((entry) => (
                      <li key={entry.activity_id} className="py-2.5 flex items-start justify-between gap-4 text-sm">
                        <div>
                          <span className="inline-block px-2 py-0.5 text-[11px] font-semibold rounded bg-slate-100 text-slate-700 mr-2">
                            {entry.module}
                          </span>
                          <span className="text-slate-800">{entry.summary}</span>
                        </div>
                        <span className="text-xs text-slate-500 shrink-0">{entry.actor}</span>
                      </li>
                    ))}
                </ul>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
};
