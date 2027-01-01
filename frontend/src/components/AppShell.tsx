import React from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  Activity,
  CheckSquare,
  FileCheck2,
  GitCompare,
  GitPullRequest,
  History,
  LayoutDashboard,
  Settings,
  Split,
} from 'lucide-react';
import { useProjectStore } from '../context/ProjectContext';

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
  const openConflicts =
    activeProject?.conflicts.filter((c) => c.status === 'Open').length ?? 0;

  // 6 workflow-aligned tabs matching the Round 1 proposal (Slides 8, 11, 12).
  // Sub-routes stay live via contextual sub-tabs so links and bookmarks keep working.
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
  ];

  const activeGroup = navItems.find((item) => item.paths.includes(pathname));

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      {/* Dark Navy / Slate Sidebar */}
      <aside className="w-64 bg-slate-900 text-slate-100 flex flex-col shrink-0 border-r border-slate-800">
        <div className="px-5 py-4 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center font-bold text-white">
              BR
            </div>
            <div>
              <div className="font-bold text-base tracking-tight text-white">BriefReady</div>
              <div className="text-[11px] text-teal-400 font-medium">Requirement Intelligence</div>
            </div>
          </div>
        </div>

        {/* Active Project Selector */}
        <div className="px-4 py-3 border-b border-slate-800 space-y-2">
          <label htmlFor="active-project-select" className="block text-[11px] uppercase tracking-wider text-slate-400 font-semibold">
            Active Project
          </label>
          <select
            id="active-project-select"
            value={activeProject?.project_id || ''}
            onChange={(e) => setActiveProjectId(e.target.value)}
            className="w-full rounded-md bg-slate-800 border border-slate-700 text-xs text-slate-100 px-2.5 py-1.5 focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {projects.length === 0 && <option value="">No projects yet</option>}
            {projects.map((p) => (
              <option key={p.project_id} value={p.project_id}>
                {p.is_demo ? `[DEMO] ${p.name}` : p.name} (v{p.version})
              </option>
            ))}
          </select>
        </div>

        {/* Primary 6-Step Navigation */}
        <nav className="flex-1 px-3 py-3 space-y-1 overflow-y-auto" aria-label="Primary Navigation">
          {navItems.map((item) => {
            const isGroupActive = item.paths.includes(pathname);
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === '/'}
                className={`flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  isGroupActive
                    ? 'bg-blue-700 text-white'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`}
              >
                <span className="flex items-center gap-2.5">
                  {item.icon}
                  <span>{item.label}</span>
                </span>
                {item.badge !== undefined && (
                  <span className="px-1.5 py-0.5 text-[11px] font-bold rounded-full bg-red-600 text-white">
                    {item.badge}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Backend, AI Readiness & Settings Shortcut */}
        <div className="px-4 py-3 border-t border-slate-800 text-xs space-y-1.5 bg-slate-950/40">
          <div className="flex items-center justify-between pb-1 border-b border-slate-800/80 mb-1.5">
            <span className="text-[11px] uppercase tracking-wider text-slate-400 font-semibold">
              Environment
            </span>
            <NavLink
              to="/settings"
              aria-label="Project Settings"
              title="Project Settings"
              className={({ isActive }) =>
                `inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[11px] font-medium transition-colors ${
                  isActive
                    ? 'bg-blue-700 text-white'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`
              }
            >
              <Settings className="w-3.5 h-3.5" />
              <span>Settings</span>
            </NavLink>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-400 flex items-center gap-1.5">
              <Activity className="w-3.5 h-3.5" />
              Server
            </span>
            <span className={health ? 'text-teal-400 font-semibold' : 'text-amber-400 font-semibold'}>
              {health ? 'Online' : 'Offline'}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-slate-400 flex items-center gap-1.5">
              <GitCompare className="w-3.5 h-3.5" />
              AI Provider
            </span>
            <span
              className={
                (health?.llm_configured ?? health?.gemini_configured)
                  ? 'text-emerald-400 font-semibold'
                  : 'text-amber-400 font-semibold'
              }
            >
              {(health?.llm_configured ?? health?.gemini_configured)
                ? health?.llm_provider === 'groq'
                  ? 'Groq'
                  : 'Gemini'
                : 'Not Set'}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content Workspace */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-white border-b border-slate-200 px-6 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <span className="text-sm font-semibold text-slate-900 truncate">
              {activeProject ? activeProject.name : 'BriefReady Workspace'}
            </span>
            {activeProject && (
              <span className="px-2 py-0.5 text-xs font-mono font-semibold rounded bg-slate-100 text-slate-700 border border-slate-200">
                v{activeProject.version}
              </span>
            )}
            {activeProject?.is_demo && (
              <span className="px-2 py-0.5 text-xs font-semibold rounded bg-amber-50 text-amber-800 border border-amber-200">
                SEED DEMO DATA (NOT LIVE AI)
              </span>
            )}
          </div>
          <div className="hidden md:flex items-center gap-2 text-xs text-slate-600 font-medium bg-slate-100 px-3 py-1.5 rounded-md border border-slate-200">
            <span className="text-blue-700 font-semibold">AI Proposes</span>
            <span>•</span>
            <span className="text-teal-700 font-semibold">Code Validates</span>
            <span>•</span>
            <span className="text-slate-900 font-semibold">Humans Approve</span>
          </div>
        </header>

        <main className="flex-1 p-6 max-w-7xl w-full mx-auto space-y-6">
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
                    `inline-flex items-center gap-1.5 px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
                      isActive
                        ? 'border-blue-700 text-blue-700'
                        : 'border-transparent text-slate-600 hover:text-slate-900 hover:border-slate-300'
                    }`
                  }
                >
                  <span>{tab.label}</span>
                  {tab.badge !== undefined && (
                    <span className="px-1.5 py-0.5 text-[11px] font-bold rounded-full bg-red-600 text-white">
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
