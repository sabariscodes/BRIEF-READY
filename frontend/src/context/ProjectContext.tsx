import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type {
  AssumptionMeter,
  BQSBreakdown,
  HealthResponse,
  SharedProjectContext,
} from '../types/briefready';
import { fetchApprovedBrief, fetchHealth } from '../api/client';
import { HEALTH_POLL_INTERVAL_MS } from '../utils/healthStatus';
import {
  loadActiveProjectId,
  loadProjectsFromLocalStorage,
  persistSnapshotsToIndexedDB,
  saveActiveProjectId,
  saveProjectsToLocalStorage,
} from '../storage/projectStorage';
import { buildSeedDemoProject } from '../data/seedDemoProject';

interface ProjectStoreValue {
  projects: SharedProjectContext[];
  activeProject: SharedProjectContext | null;
  health: HealthResponse | null;
  bqs: BQSBreakdown | null;
  assumptionMeter: AssumptionMeter | null;
  setActiveProjectId: (id: string) => void;
  upsertProject: (ctx: SharedProjectContext) => void;
  deleteProject: (id: string) => void;
  loadSeedDemo: () => SharedProjectContext;
  refreshHealth: () => Promise<void>;
  refreshMetrics: (ctx: SharedProjectContext) => Promise<void>;
}

const ProjectStoreContext = createContext<ProjectStoreValue | null>(null);

export const ProjectProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [projects, setProjects] = useState<SharedProjectContext[]>(() => loadProjectsFromLocalStorage());
  const [activeId, setActiveId] = useState<string | null>(() => loadActiveProjectId());
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [bqs, setBqs] = useState<BQSBreakdown | null>(null);
  const [assumptionMeter, setAssumptionMeter] = useState<AssumptionMeter | null>(null);

  const activeProject = useMemo(() => {
    if (projects.length === 0) return null;
    return projects.find((p) => p.project_id === activeId) || projects[0];
  }, [projects, activeId]);

  useEffect(() => {
    saveProjectsToLocalStorage(projects);
  }, [projects]);

  useEffect(() => {
    saveActiveProjectId(activeProject?.project_id ?? null);
  }, [activeProject?.project_id]);

  const refreshHealth = useCallback(async () => {
    try {
      const h = await fetchHealth();
      setHealth(h);
    } catch {
      setHealth(null);
    }
  }, []);

  const refreshMetrics = useCallback(async (ctx: SharedProjectContext) => {
    try {
      const res = await fetchApprovedBrief({ project_context: ctx });
      setBqs(res.bqs);
      setAssumptionMeter(res.assumption_meter);
    } catch {
      // Leave previous metrics if backend offline
    }
  }, []);

  useEffect(() => {
    void refreshHealth();
    const intervalId = window.setInterval(() => {
      void refreshHealth();
    }, HEALTH_POLL_INTERVAL_MS);
    const refreshNow = () => {
      void refreshHealth();
    };
    window.addEventListener('online', refreshNow);
    window.addEventListener('focus', refreshNow);
    return () => {
      window.clearInterval(intervalId);
      window.removeEventListener('online', refreshNow);
      window.removeEventListener('focus', refreshNow);
    };
  }, [refreshHealth]);

  useEffect(() => {
    if (activeProject) {
      void refreshMetrics(activeProject);
      void persistSnapshotsToIndexedDB(activeProject.project_id, activeProject.snapshots);
    } else {
      setBqs(null);
      setAssumptionMeter(null);
    }
  }, [activeProject, refreshMetrics]);

  const upsertProject = useCallback((ctx: SharedProjectContext) => {
    setProjects((prev) => {
      const exists = prev.some((p) => p.project_id === ctx.project_id);
      return exists ? prev.map((p) => (p.project_id === ctx.project_id ? ctx : p)) : [ctx, ...prev];
    });
    setActiveId(ctx.project_id);
    void persistSnapshotsToIndexedDB(ctx.project_id, ctx.snapshots);
  }, []);

  const deleteProject = useCallback((id: string) => {
    setProjects((prev) => prev.filter((p) => p.project_id !== id));
    setActiveId((cur) => (cur === id ? null : cur));
  }, []);

  const loadSeedDemo = useCallback(() => {
    const demo = buildSeedDemoProject();
    // Ensure snapshot v1 mirrors initial demo state cleanly
    demo.snapshots[0] = {
      ...demo.snapshots[0],
      requirements: JSON.parse(JSON.stringify(demo.requirements)),
      interpretations: JSON.parse(JSON.stringify(demo.interpretations)),
      decisions: [],
      conflicts: [],
    };
    upsertProject(demo);
    return demo;
  }, [upsertProject]);

  const value: ProjectStoreValue = {
    projects,
    activeProject,
    health,
    bqs,
    assumptionMeter,
    setActiveProjectId: setActiveId,
    upsertProject,
    deleteProject,
    loadSeedDemo,
    refreshHealth,
    refreshMetrics,
  };

  return <ProjectStoreContext.Provider value={value}>{children}</ProjectStoreContext.Provider>;
};

export function useProjectStore(): ProjectStoreValue {
  const ctx = useContext(ProjectStoreContext);
  if (!ctx) throw new Error('useProjectStore must be used inside ProjectProvider');
  return ctx;
}
