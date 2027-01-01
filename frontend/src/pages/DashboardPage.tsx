import React from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  CheckCircle2,
  ClipboardList,
  Clock,
  FilePlus2,
  FileSearch,
  FolderKanban,
  GitPullRequest,
  HelpCircle,
  MessageSquarePlus,
  ShieldAlert,
  Sparkles,
  Split,
  User,
} from 'lucide-react';
import { useProjectStore } from '../context/ProjectContext';
import { AssumptionMeterCard, BqsPanelCard } from '../components/MetricPanels';
import { EmptyProjectBanner } from '../components/StatusBadges';

const activityModuleStyles = (module: string): string => {
  if (module.startsWith('M1')) return 'bg-blue-50 text-blue-700 border-blue-200';
  if (module.startsWith('M2')) return 'bg-violet-50 text-violet-700 border-violet-200';
  if (module.startsWith('M3')) return 'bg-teal-50 text-teal-700 border-teal-200';
  if (module.startsWith('M4')) return 'bg-amber-50 text-amber-800 border-amber-200';
  if (module.startsWith('M5')) return 'bg-emerald-50 text-emerald-700 border-emerald-200';
  return 'bg-slate-100 text-slate-700 border-slate-200';
};

const formatActivityTimestamp = (timestamp: string): string => {
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return timestamp;
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
};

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
    {
      label: 'Total Requirements',
      value: reqs.length,
      sub: 'Extracted nodes',
      icon: ClipboardList,
      iconClass: 'bg-slate-100 text-slate-600',
      valueClass: 'text-slate-900',
    },
    {
      label: 'Confirmed',
      value: confirmed,
      sub: 'Explicitly stated',
      icon: CheckCircle2,
      iconClass: 'bg-emerald-50 text-emerald-600',
      valueClass: 'text-emerald-700',
    },
    {
      label: 'Unclear',
      value: unclear,
      sub: 'Needs Two Readings',
      icon: HelpCircle,
      iconClass: 'bg-amber-50 text-amber-600',
      valueClass: 'text-amber-700',
    },
    {
      label: 'Missing',
      value: missing,
      sub: 'Omitted by client',
      icon: AlertTriangle,
      iconClass: 'bg-slate-100 text-slate-600',
      valueClass: 'text-slate-700',
    },
    {
      label: 'Active Conflicts',
      value: activeConflicts,
      sub: 'Held in Conflict Card',
      icon: ShieldAlert,
      iconClass: 'bg-red-50 text-red-600',
      valueClass: 'text-red-700',
    },
    {
      label: 'Pending Decisions',
      value: pendingDecisions,
      sub: 'Awaiting human gate',
      icon: Clock,
      iconClass: 'bg-blue-50 text-blue-600',
      valueClass: 'text-blue-700',
    },
  ];

  const decisionActions = [
    {
      to: '/analysis',
      step: '01',
      title: 'Inspect Quote Verification & Graph',
      description: 'Verify each requirement quote against source evidence.',
      icon: FileSearch,
    },
    {
      to: '/readings',
      step: '02',
      title: 'Compare Two Readings & Scope Strips',
      description: 'Review both interpretations and scope divergence.',
      icon: Split,
    },
    {
      to: '/updates',
      step: '03',
      title: 'Reconcile Follow-Up Client Reply',
      description: 'Merge new client input and detect conflicts.',
      icon: MessageSquarePlus,
    },
    {
      to: '/diff',
      step: '04',
      title: 'Review Scope Diff & Approve Merge',
      description: 'Human gate: approve, keep, or request clarification.',
      icon: GitPullRequest,
    },
  ];

  const activity = activeProject
    ? [...activeProject.activity_log].reverse().slice(0, 8)
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 space-y-1.5">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Project Decision Dashboard
          </h1>
          <p className="max-w-2xl text-sm text-slate-600">
            Monitor requirement clarity, unresolved assumptions, and human decisions before
            development begins.
          </p>
          {activeProject && (
            <div className="flex flex-wrap items-center gap-2 pt-1 text-xs text-slate-600">
              <span className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2 py-1 font-medium text-slate-700 shadow-sm">
                <FolderKanban className="w-3.5 h-3.5 shrink-0 text-slate-500" />
                <span className="truncate">{activeProject.name}</span>
              </span>
              {activeProject.client_name && (
                <span className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2 py-1 text-slate-600 shadow-sm">
                  <Building2 className="w-3.5 h-3.5 shrink-0 text-slate-500" />
                  <span className="truncate">{activeProject.client_name}</span>
                </span>
              )}
              <span className="inline-flex items-center rounded-md border border-slate-200 bg-white px-2 py-1 font-mono text-[11px] font-semibold text-slate-700 shadow-sm">
                v{activeProject.version}
              </span>
            </div>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => loadSeedDemo()}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 shadow-sm transition-colors hover:border-slate-400 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
          >
            <Sparkles className="w-4 h-4 text-amber-500" />
            Load Seed Demo Project
          </button>
          <Link
            to="/intake"
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-blue-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2"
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
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
            {statCards.map((st) => {
              const Icon = st.icon;
              return (
                <div
                  key={st.label}
                  className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition-shadow hover:shadow-md"
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-xs font-medium leading-snug text-slate-500">
                      {st.label}
                    </span>
                    <span
                      className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${st.iconClass}`}
                    >
                      <Icon className="w-4 h-4" />
                    </span>
                  </div>
                  <div
                    className={`mt-2 text-3xl font-bold leading-none tracking-tight tabular-nums ${st.valueClass}`}
                  >
                    {st.value}
                  </div>
                  <div className="mt-2 text-[11px] text-slate-500">{st.sub}</div>
                </div>
              );
            })}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <AssumptionMeterCard meter={assumptionMeter} />
            <BqsPanelCard bqs={bqs} />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Decision Loop Actions</h3>
                <p className="text-xs text-slate-500">Follow the workflow in order</p>
              </div>
              <div className="space-y-2">
                {decisionActions.map((action) => {
                  const Icon = action.icon;
                  return (
                    <Link
                      key={action.to}
                      to={action.to}
                      className="group flex items-center gap-3 rounded-xl border border-slate-200 bg-white p-3 transition-colors hover:border-blue-300 hover:bg-blue-50/50"
                    >
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-600 transition-colors group-hover:bg-blue-600 group-hover:text-white">
                        <Icon className="w-4 h-4" />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                          Step {action.step}
                        </span>
                        <span className="block text-sm font-medium text-slate-800 group-hover:text-blue-800">
                          {action.title}
                        </span>
                        <span className="block text-xs text-slate-500">
                          {action.description}
                        </span>
                      </span>
                      <ArrowRight className="w-4 h-4 shrink-0 text-slate-300 transition-colors group-hover:text-blue-600" />
                    </Link>
                  );
                })}
              </div>
            </div>

            <div className="lg:col-span-2 rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">Recent Project Activity</h3>
                <p className="text-xs text-slate-500">
                  Latest events recorded across workflow modules
                </p>
              </div>
              {activity.length === 0 ? (
                <p className="text-sm text-slate-500">No activity recorded yet.</p>
              ) : (
                <ol className="space-y-0">
                  {activity.map((entry, index) => (
                    <li key={entry.activity_id} className="relative flex gap-3 pb-4 last:pb-0">
                      <div className="flex flex-col items-center">
                        <span
                          className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-blue-600 ring-4 ring-blue-50"
                          aria-hidden="true"
                        />
                        {index < activity.length - 1 && (
                          <span
                            className="mt-1 w-px flex-1 bg-slate-200"
                            aria-hidden="true"
                          />
                        )}
                      </div>
                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                          <span
                            className={`inline-flex items-center rounded-md border px-1.5 py-0.5 text-[11px] font-semibold ${activityModuleStyles(entry.module)}`}
                          >
                            {entry.module}
                          </span>
                          <span className="text-xs text-slate-400">
                            {formatActivityTimestamp(entry.timestamp)}
                          </span>
                        </div>
                        <p className="break-words text-sm text-slate-800">{entry.summary}</p>
                        <div className="flex items-center gap-1.5 text-xs text-slate-500">
                          <User className="w-3.5 h-3.5 shrink-0" />
                          <span className="truncate">{entry.actor}</span>
                        </div>
                      </div>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
};
