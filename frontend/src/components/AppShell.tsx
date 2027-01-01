import React, { useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  Activity,
  CheckSquare,
  FileCheck2,
  GitCompare,
  GitPullRequest,
  GraduationCap,
  History,
  LayoutDashboard,
  Menu,
  Settings,
  Split,
  X,
} from 'lucide-react';
import { useProjectStore } from '../context/ProjectContext';
import { getAiProviderLabel, isServerOnline } from '../utils/healthStatus';

interface SubTabItem {
  to: string;
  label: string;
  badge?: number;
}

interface NavGroupItem {
  to: string;
  label: string;
  icon: React.ReactNode;
  paths: string[];
  badge?: number;
  subTabs?: SubTabItem[];
}

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { pathname } = useLocation();
  const { projects, activeProject, setActiveProjectId, health } = useProjectStore();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const openConflicts =
    activeProject?.conflicts.filter((c) => c.status === 'Open').length ?? 0;
  const serverOnline = isServerOnline(health);
  const aiProviderText = getAiProviderLabel(health);

  // 6 workflow-aligned tabs matching the Round 1 proposal (Slides 8, 11, 12),
  // plus the Tutorial tab. Sub-routes stay live via contextual sub-tabs so links
  // and bookmarks keep working.
  const navItems: NavGroupItem[] = [
    {
      to: '/',
      label: 'Dashboard',
      icon: <LayoutDashboard className="w-4 h-4" />,
      paths: ['/'],
    },
    {
      to: activeProject ? '/analysis' : '/intake',
      label: 'Requirements',
      icon: <CheckSquare className="w-4 h-4" />,
      paths: ['/intake', '/analysis'],
      subTabs: [
        { to: '/intake', label: 'Intake' },
        { to: '/analysis', label: 'Requirements' },
      ],
    },
    {
      to: '/readings',
      label: 'Two Readings',
      icon: <Split className="w-4 h-4" />,
      paths: ['/readings', '/decisions'],
      subTabs: [
        { to: '/readings', label: 'Reading Cards' },
        { to: '/decisions', label: 'Decision Support' },
      ],
    },
    {
      to: '/diff',
      label: 'Changes & Diff',
      icon: <GitPullRequest className="w-4 h-4" />,
      paths: ['/updates', '/conflicts', '/diff'],
      badge: openConflicts > 0 ? openConflicts : undefined,
      subTabs: [
        { to: '/updates', label: 'Client Reply' },
        {
          to: '/conflicts',
          label: 'Conflicts',
          badge: openConflicts > 0 ? openConflicts : undefined,
        },
        { to: '/diff', label: 'Scope Diff' },
      ],
    },
    {
      to: '/replay',
      label: 'Decision Replay',
      icon: <History className="w-4 h-4" />,
      paths: ['/replay'],
    },
    {
      to: '/brief',
      label: 'Approved Brief',
      icon: <FileCheck2 className="w-4 h-4" />,
      paths: ['/brief'],
    },
    {
      to: '/tutorial',
      label: 'Tutorial',
      icon: <GraduationCap className="w-4 h-4" />,
      paths: ['/tutorial'],
    },
  ];

  const activeGroup = navItems.find((item) => item.paths.includes(pathname));

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {mobileNavOpen && (
        <div
          role="presentation"
          onClick={() => setMobileNavOpen(false)}
          className="fixed inset-0 z-30 bg-slate-900/50 md:hidden"
          aria-hidden="true"
        />
      )}

      {/* Dark Navy / Slate Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 shrink-0 flex-col border-r border-slate-800 bg-slate-900 text-slate-100 transition-transform duration-200 ease-out md:sticky md:top-0 md:bottom-auto md:h-screen md:translate-x-0 ${
          mobileNavOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center justify-between gap-2 border-b border-slate-800 px-5 py-4">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-sm font-bold tracking-tight text-white shadow-sm ring-1 ring-inset ring-blue-400/40">
              BR
            </div>
            <div className="min-w-0">
              <div className="truncate text-base font-bold tracking-tight text-white">BriefReady</div>
              <div className="truncate text-[11px] font-medium text-teal-400">
                Requirement Intelligence
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileNavOpen(false)}
            className="rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-slate-800 hover:text-white md:hidden"
            aria-label="Close navigation"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Active Project Selector */}
        <div className="space-y-2 border-b border-slate-800 px-4 py-3">
          <label
            htmlFor="active-project-select"
            className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400"
          >
            Active Project
          </label>
          <select
            id="active-project-select"
            value={activeProject?.project_id || ''}
            onChange={(e) => setActiveProjectId(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-2 text-xs text-slate-100 transition-colors focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {projects.length === 0 && <option value="">No projects yet</option>}
            {projects.map((p) => (
              <option key={p.project_id} value={p.project_id}>
                {p.is_demo ? `[DEMO] ${p.name}` : p.name} (v{p.version})
              </option>
            ))}
          </select>
        </div>

        {/* Primary 6-Tab Navigation */}
        <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-3" aria-label="Primary Navigation">
          {navItems.map((item) => {
            const isGroupActive = item.paths.includes(pathname);
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                onClick={() => setMobileNavOpen(false)}
                className={`group relative flex items-center justify-between gap-2 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  isGroupActive
                    ? 'bg-slate-800 text-white'
                    : 'text-slate-300 hover:bg-slate-800/60 hover:text-white'
                }`}
              >
                {isGroupActive && (
                  <span
                    className="absolute left-0 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full bg-blue-500"
                    aria-hidden="true"
                  />
                )}
                <span className="flex min-w-0 items-center gap-2.5">
                  <span
                    className={`flex h-4 w-4 shrink-0 items-center justify-center ${
                      isGroupActive ? 'text-blue-300' : 'text-slate-400 group-hover:text-slate-200'
                    }`}
                  >
                    {item.icon}
                  </span>
                  <span
                    className={`truncate ${
                      isGroupActive ? 'text-white' : 'text-slate-300 group-hover:text-white'
                    }`}
                  >
                    {item.label}
                  </span>
                </span>
                {item.badge !== undefined && (
                  <span className="shrink-0 rounded-full bg-red-600 px-1.5 py-0.5 text-[11px] font-bold leading-none text-white">
                    {item.badge}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Server, AI Readiness & Settings Shortcut */}
        <div className="space-y-2 border-t border-slate-800 bg-slate-950/50 px-4 py-3 text-xs">
          <div className="flex items-center justify-between border-b border-slate-800/80 pb-1.5">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Environment
            </span>
            <NavLink
              to="/settings"
              aria-label="Project Settings"
              title="Project Settings"
              onClick={() => setMobileNavOpen(false)}
              className={({ isActive }) =>
                `inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium transition-colors ${
                  isActive
                    ? 'bg-blue-700 text-white'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`
              }
            >
              <Settings className="h-3.5 w-3.5" />
              <span>Settings</span>
            </NavLink>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-2 text-slate-400">
              <span
                className={`h-2 w-2 shrink-0 rounded-full ${serverOnline ? 'bg-emerald-400' : 'bg-amber-400'}`}
                aria-hidden="true"
              />
              <Activity className="h-3.5 w-3.5" />
              Server
            </span>
            <span
              className={
                serverOnline
                  ? 'font-semibold text-emerald-400'
                  : 'font-semibold text-amber-400'
              }
            >
              {serverOnline ? 'Online' : 'Offline'}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-2 text-slate-400">
              <span
                className={`h-2 w-2 shrink-0 rounded-full ${
                  aiProviderText !== 'Not Set' ? 'bg-emerald-400' : 'bg-amber-400'
                }`}
                aria-hidden="true"
              />
              <GitCompare className="h-3.5 w-3.5" />
              AI Provider
            </span>
            <span
              className={
                aiProviderText !== 'Not Set'
                  ? 'font-semibold text-emerald-400'
                  : 'font-semibold text-amber-400'
              }
            >
              {aiProviderText}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content Workspace */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex min-h-14 shrink-0 flex-wrap items-center justify-between gap-x-3 gap-y-2 border-b border-slate-200 bg-white px-4 py-2 sm:px-6">
          <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 sm:gap-x-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              className="-ml-1 rounded-lg p-1.5 text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900 md:hidden"
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <span className="truncate text-sm font-semibold text-slate-900">
              {activeProject ? activeProject.name : 'BriefReady Workspace'}
            </span>
            {activeProject && (
              <span className="shrink-0 rounded border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-700">
                v{activeProject.version}
              </span>
            )}
            {activeProject?.is_demo && (
              <span className="whitespace-nowrap rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800 sm:text-xs">
                SEED DEMO DATA (NOT LIVE AI)
              </span>
            )}
          </div>
          <div className="hidden items-center gap-2 rounded-md border border-slate-200 bg-slate-100 px-3 py-1.5 text-xs font-medium text-slate-600 md:flex">
            <span className="font-semibold text-blue-700">AI Proposes</span>
            <span>•</span>
            <span className="font-semibold text-teal-700">Code Validates</span>
            <span>•</span>
            <span className="font-semibold text-slate-900">Humans Approve</span>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 space-y-6 p-4 sm:p-6">
          {activeGroup?.subTabs && (
            <nav
              aria-label={`${activeGroup.label} Views`}
              className="flex flex-wrap items-center gap-1 border-b border-slate-200"
            >
              {activeGroup.subTabs.map((tab) => (
                <NavLink
                  key={tab.to}
                  to={tab.to}
                  className={({ isActive }) =>
                    `inline-flex items-center gap-1.5 border-b-2 -mb-px px-4 py-2 text-sm font-medium transition-colors ${
                      isActive
                        ? 'border-blue-700 text-blue-700'
                        : 'border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900'
                    }`
                  }
                >
                  <span>{tab.label}</span>
                  {tab.badge !== undefined && (
                    <span className="rounded-full bg-red-600 px-1.5 py-0.5 text-[11px] font-bold leading-none text-white">
                      {tab.badge}
                    </span>
                  )}
                </NavLink>
              ))}
            </nav>
          )}
          {children}
        </main>
      </div>
    </div>
  );
};
