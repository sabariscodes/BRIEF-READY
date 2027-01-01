import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { ProjectProvider } from '../context/ProjectContext';
import { ReplayPage } from '../pages/ReplayPage';
import * as apiClient from '../api/client';
import { buildSeedDemoProject } from '../data/seedDemoProject';
import type {
  RequirementNode,
  SharedProjectContext,
  VersionSnapshot,
} from '../types/briefready';

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client');
  return {
    ...actual,
    fetchHealth: vi.fn(),
    fetchApprovedBrief: vi.fn(),
  };
});

const mockedClient = vi.mocked(apiClient);

function makeReq(id: string, title: string): RequirementNode {
  return {
    requirement_id: id,
    title,
    description: `${title} description.`,
    category: 'functional',
    source_quote: title,
    additional_evidence: [],
    source_input_id: 'IN-01',
    state: 'Confirmed',
    approval_status: 'Approved',
    depends_on: [],
    implied_screens: 0,
    implied_tables: 0,
    version: 1,
    history: [],
    quote_verified: true,
    review_flagged: false,
    verification_note: null,
    ambiguous_terms: [],
  };
}

function makeSnapshot(
  version: number,
  title: string,
  summary: string,
  bqs: number,
  timestamp: string,
  requirements: RequirementNode[],
  overrides: Partial<VersionSnapshot> = {}
): VersionSnapshot {
  const now = new Date().toISOString();
  return {
    version,
    timestamp,
    trigger_action: 'M1_ANALYZE',
    summary,
    requirements,
    interpretations: [],
    decisions: [],
    conflicts: [],
    bqs_score: bqs,
    assumption_unconfirmed_pct: 25,
    activity_log: [],
    brief_overrides: {},
    ...overrides,
  };
}

function makeProject(
  projectId: string,
  snapshots: VersionSnapshot[],
  overrides: Partial<SharedProjectContext> = {}
): SharedProjectContext {
  const project = buildSeedDemoProject();
  project.project_id = projectId;
  project.name = `Project ${projectId}`;
  project.client_name = 'Client';
  project.version = snapshots[snapshots.length - 1]?.version ?? 1;
  project.is_demo = false;
  project.requirements = snapshots[snapshots.length - 1]?.requirements ?? [makeReq('REQ-01', 'Current')];
  project.interpretations = [];
  project.decisions = [];
  project.comparisons = [];
  project.conflicts = [];
  project.pending_diff = null;
  project.snapshots = snapshots;
  project.activity_log = [];
  return { ...project, ...overrides };
}

function renderReplay(projects: SharedProjectContext[], activeId: string) {
  window.localStorage.setItem('briefready.projects.v1', JSON.stringify(projects));
  window.localStorage.setItem('briefready.active_project_id.v1', activeId);
  return render(
    <ProjectProvider>
      <MemoryRouter initialEntries={['/replay']}>
        <ReplayPage />
      </MemoryRouter>
    </ProjectProvider>
  );
}

describe('Decision Replay snapshot timeline', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.clearAllMocks();
    mockedClient.fetchHealth.mockResolvedValue({
      status: 'ok',
      service: 'briefready-backend',
      version: '1.0.0',
      gemini_configured: true,
      gemini_model: 'gemini-2.5-flash',
    });
    mockedClient.fetchApprovedBrief.mockImplementation(async (payload) => ({
      brief: {} as never,
      bqs: { total_score: 70, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 30,
        confirmed_percentage: 70,
        unresolved_count: 1,
        total_count: 3,
        high_blocking_unresolved: [],
      },
      replay_version: payload.snapshot_version ?? payload.project_context.version,
      project_context: payload.project_context,
    }));
  });

  it('orders snapshots chronologically, labels versions uniquely, and stays stable on repeated rendering', async () => {
    const v1 = makeSnapshot(
      1,
      'First snapshot requirement',
      'Initial extraction v1',
      65,
      '2026-01-01T00:00:00+00:00',
      [makeReq('REQ-01', 'First snapshot requirement')],
      { snapshot_id: 'SNAP-ordered-v1' }
    );
    const v2 = makeSnapshot(
      2,
      'Second snapshot requirement',
      'Decision recorded v2',
      70,
      '2026-01-02T00:00:00+00:00',
      [makeReq('REQ-02', 'Second snapshot requirement')],
      { snapshot_id: 'SNAP-ordered-v2', trigger_action: 'M3_HUMAN_DECISION' }
    );
    const v3 = makeSnapshot(
      3,
      'Third snapshot requirement',
      'Merged changes v3',
      75,
      '2026-01-03T00:00:00+00:00',
      [makeReq('REQ-03', 'Third snapshot requirement')],
      { snapshot_id: 'SNAP-ordered-v3', trigger_action: 'M5_APPROVE_MERGE' }
    );
    const project = makeProject('proj-ordered', [v3, v1, v2]);
    const beforeSnapshots = JSON.parse(JSON.stringify(project.snapshots));
    const user = userEvent.setup();

    const view = renderReplay([project], project.project_id);

    await waitFor(() => {
      expect(screen.getByText('Snapshot Timeline (3)')).toBeInTheDocument();
    });
    expect(screen.getByText('Requirements in v3 (1)')).toBeInTheDocument();
    expect(screen.getByText('Third snapshot requirement')).toBeInTheDocument();

    const timelineButtons = screen
      .getAllByRole('button', { name: /Version v[123]/ })
      .map((button) => button.textContent || '');
    expect(timelineButtons).toHaveLength(3);
    expect(timelineButtons[0]).toContain('Version v3');
    expect(timelineButtons[1]).toContain('Version v2');
    expect(timelineButtons[2]).toContain('Version v1');

    await user.click(screen.getByRole('button', { name: /Version v1/i }));
    await waitFor(() => {
      expect(screen.getByText('Requirements in v1 (1)')).toBeInTheDocument();
    });
    expect(screen.getByText('First snapshot requirement')).toBeInTheDocument();

    // Re-render with a fresh provider; the timeline must not duplicate entries.
    view.unmount();
    renderReplay([project], project.project_id);
    await waitFor(() => {
      expect(screen.getByText('Snapshot Timeline (3)')).toBeInTheDocument();
    });
    expect(screen.getAllByRole('button', { name: /Version v[123]/ })).toHaveLength(3);
    const stored = JSON.parse(
      window.localStorage.getItem('briefready.projects.v1') || '[]'
    )[0] as SharedProjectContext;
    expect(stored.snapshots).toEqual(beforeSnapshots);
  });

  it('collapses legacy duplicate v1 snapshots for display without modifying stored history', async () => {
    const initialRequirements = Array.from({ length: 8 }, (_, idx) =>
      makeReq(`REQ-0${idx + 1}`, `Initial requirement ${idx + 1}`)
    );
    const duplicateRequirements = Array.from({ length: 2 }, (_, idx) =>
      makeReq(`REQ-0${idx + 1}`, `Follow-up requirement ${idx + 1}`)
    );
    const initialV1 = makeSnapshot(
      1,
      'Initial',
      'Initial M1 extraction (8 items, 0 unverified).',
      58.75,
      '2026-01-01T00:00:00+00:00',
      initialRequirements
    );
    const duplicateV1 = makeSnapshot(
      1,
      'Duplicate',
      'Initial M1 extraction (2 items, 0 unverified).',
      60,
      '2026-01-02T00:00:00+00:00',
      duplicateRequirements
    );
    const project = makeProject('proj-legacy-duplicate', [initialV1, duplicateV1], {
      version: 1,
    });
    const beforeSnapshots = JSON.parse(JSON.stringify(project.snapshots));

    renderReplay([project], project.project_id);

    await waitFor(() => {
      expect(screen.getByText('Snapshot Timeline (1)')).toBeInTheDocument();
    });
    expect(screen.getAllByRole('button', { name: /Version v1/i })).toHaveLength(1);
    expect(screen.getByText(/BQS 58.75/)).toBeInTheDocument();
    expect(screen.queryByText(/BQS 60/)).not.toBeInTheDocument();
    expect(screen.getByText('Requirements in v1 (8)')).toBeInTheDocument();
    expect(screen.getByText('Initial requirement 1')).toBeInTheDocument();
    expect(screen.queryByText('Follow-up requirement 1')).not.toBeInTheDocument();

    const stored = JSON.parse(
      window.localStorage.getItem('briefready.projects.v1') || '[]'
    )[0] as SharedProjectContext;
    expect(stored.snapshots).toEqual(beforeSnapshots);
    expect(stored.snapshots).toHaveLength(2);
  });

  it('keeps different project histories separate and filters cross-project or demo snapshots', async () => {
    const ownSnapshot = makeSnapshot(
      1,
      'Real',
      'Real initial snapshot',
      62,
      '2026-01-01T00:00:00+00:00',
      [makeReq('REQ-01', 'Real project requirement')],
      { project_id: 'proj-real', snapshot_id: 'SNAP-real-v1' }
    );
    const foreignSnapshot = makeSnapshot(
      2,
      'Foreign',
      'Foreign project snapshot',
      80,
      '2026-01-02T00:00:00+00:00',
      [makeReq('REQ-02', 'Foreign project requirement')],
      { project_id: 'proj-other', snapshot_id: 'SNAP-other-v2' }
    );
    const demoLeakSnapshot = makeSnapshot(
      3,
      'Demo',
      'Initial seed extraction (5 requirements).',
      57.5,
      '2026-01-03T00:00:00+00:00',
      [makeReq('REQ-03', 'Demo seed requirement')],
      { trigger_action: 'SEED_DEMO_INIT' }
    );
    const realProject = makeProject(
      'proj-real',
      [ownSnapshot, foreignSnapshot, demoLeakSnapshot],
      { version: 3 }
    );

    const betaV1 = makeSnapshot(
      1,
      'Beta',
      'Beta initial snapshot',
      64,
      '2026-01-01T00:00:00+00:00',
      [makeReq('REQ-04', 'Beta initial requirement')],
      { project_id: 'proj-beta', snapshot_id: 'SNAP-beta-v1' }
    );
    const betaV2 = makeSnapshot(
      2,
      'Beta next',
      'Beta next snapshot',
      68,
      '2026-01-02T00:00:00+00:00',
      [makeReq('REQ-05', 'Beta next requirement')],
      { project_id: 'proj-beta', snapshot_id: 'SNAP-beta-v2' }
    );
    const betaProject = makeProject('proj-beta', [betaV1, betaV2], { version: 2 });

    const realView = renderReplay([realProject, betaProject], 'proj-real');
    await waitFor(() => {
      expect(screen.getByText('Snapshot Timeline (1)')).toBeInTheDocument();
    });
    expect(screen.getByText('Real initial snapshot')).toBeInTheDocument();
    expect(screen.queryByText('Foreign project snapshot')).not.toBeInTheDocument();
    expect(screen.queryByText('Initial seed extraction (5 requirements).')).not.toBeInTheDocument();
    expect(screen.queryByText('Beta initial snapshot')).not.toBeInTheDocument();
    realView.unmount();

    renderReplay([realProject, betaProject], 'proj-beta');
    await waitFor(() => {
      expect(screen.getByText('Snapshot Timeline (2)')).toBeInTheDocument();
    });
    expect(screen.getByText('Beta next snapshot')).toBeInTheDocument();
    expect(screen.getByText('Beta initial snapshot')).toBeInTheDocument();
    expect(screen.queryByText('Real initial snapshot')).not.toBeInTheDocument();
    expect(screen.queryByText('Real project requirement')).not.toBeInTheDocument();
    expect(
      screen
        .getAllByRole('button', { name: /Version v[12]/ })
        .map((button) => button.textContent || '')
    ).toEqual([
      expect.stringContaining('Version v2'),
      expect.stringContaining('Version v1'),
    ]);

    // Demo projects retain their own seed snapshot once loaded.
    const demo = buildSeedDemoProject();
    const demoView = renderReplay([demo], demo.project_id);
    demoView.unmount();
    renderReplay([demo], demo.project_id);
    await waitFor(() => {
      expect(screen.getByText('Snapshot Timeline (1)')).toBeInTheDocument();
    });
    expect(screen.getByText(/Demo Loaded/)).toBeInTheDocument();
    expect(screen.queryByText('Real initial snapshot')).not.toBeInTheDocument();
  });
});
