import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { ProjectProvider } from '../context/ProjectContext';
import { BriefPage } from '../pages/BriefPage';
import { ReplayPage } from '../pages/ReplayPage';
import * as apiClient from '../api/client';
import { buildSeedDemoProject } from '../data/seedDemoProject';
import type {
  ApprovalStatus,
  BriefResponse,
  RequirementNode,
  RequirementState,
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

function makeRequirement(
  requirementId: string,
  title: string,
  state: RequirementState,
  approvalStatus: ApprovalStatus,
  dependsOn: string[] = []
): RequirementNode {
  return {
    requirement_id: requirementId,
    title,
    description: `${title} description.`,
    category: 'functional',
    source_quote: `${title} source quote`,
    source_input_id: 'IN-01',
    state,
    approval_status: approvalStatus,
    depends_on: dependsOn,
    implied_screens: 1,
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
  triggerAction: string,
  summary: string,
  requirements: RequirementNode[],
  bqsScore: number
): VersionSnapshot {
  return {
    version,
    timestamp: new Date().toISOString(),
    trigger_action: triggerAction,
    summary,
    requirements,
    interpretations: [],
    decisions: [],
    conflicts: [],
    bqs_score: bqsScore,
    assumption_unconfirmed_pct: 40,
    activity_log: [],
    brief_overrides: {},
  };
}

function makeProject(): SharedProjectContext {
  const project = buildSeedDemoProject();
  project.project_id = 'ecommerce-integrity-test';
  project.name = 'E-Commerce Integrity Test';
  project.client_name = 'Acme Retail';
  project.version = 3;
  const currentRequirements = [
    makeRequirement('REQ-07', 'Add Items to Cart', 'Unclear', 'NeedsClarification'),
    makeRequirement('REQ-08', 'Place Orders', 'Confirmed', 'NeedsClarification', ['REQ-07']),
    makeRequirement('REQ-09', 'Returns Policy', 'Missing', 'Pending'),
    makeRequirement('REQ-10', 'Order Status Sync', 'Conflict', 'Pending'),
    makeRequirement('REQ-11', 'Loyalty Points', 'Confirmed', 'Pending'),
  ];
  const historicalRequirements = [
    makeRequirement('REQ-07', 'Add Items to Cart', 'Confirmed', 'Approved'),
    makeRequirement('REQ-08', 'Place Orders', 'Confirmed', 'Approved', ['REQ-07']),
    makeRequirement('REQ-09', 'Returns Policy', 'Confirmed', 'Approved'),
    makeRequirement('REQ-10', 'Order Status Sync', 'Confirmed', 'Approved'),
    makeRequirement('REQ-11', 'Loyalty Points', 'Confirmed', 'Pending'),
  ];
  project.requirements = currentRequirements;
  project.interpretations = [];
  project.decisions = [];
  project.comparisons = [];
  project.conflicts = [];
  project.pending_diff = null;
  project.snapshots = [
    makeSnapshot(
      2,
      'M3_HUMAN_DECISION',
      'Historic approval of order placement',
      historicalRequirements,
      75
    ),
    makeSnapshot(
      3,
      'M5_REQUEST_CLARIFICATION',
      'Requested clarification; resolved conflicts: CONF-01=RequestClarification (v3).',
      currentRequirements,
      65
    ),
  ];
  return project;
}

function makeBriefResponse(project: SharedProjectContext, snapshotVersion?: number): BriefResponse {
  return {
    brief: {
      project_id: project.project_id,
      project_name: project.name,
      client_name: project.client_name,
      version: snapshotVersion ?? project.version,
      generated_at: new Date().toISOString(),
      is_demo: false,
      overview: 'Approved Project Brief v3 overview.',
      confirmed_requirements: [],
      functional_requirements: [],
      non_functional_requirements: [],
      user_roles: [],
      technical_constraints: [],
      deadlines_and_deliverables: [],
      approved_interpretations: [],
      decisions_and_rationale: [],
      interpretation_context_warnings: [],
      dependencies: [],
      deliverables_checklist: [],
      unresolved_questions: [
        {
          requirement_id: 'REQ-07',
          title: 'Add Items to Cart',
          state: 'Unclear',
          approval_status: 'NeedsClarification',
          reason: 'Direct conflict target requires client clarification.',
        },
        {
          requirement_id: 'REQ-08',
          title: 'Place Orders',
          state: 'Confirmed',
          approval_status: 'NeedsClarification',
          reason: 'Requirement is Confirmed / NeedsClarification',
        },
        {
          requirement_id: 'REQ-09',
          title: 'Returns Policy',
          state: 'Missing',
          approval_status: 'Pending',
          reason: 'Omitted by client.',
        },
        {
          requirement_id: 'REQ-10',
          title: 'Order Status Sync',
          state: 'Conflict',
          approval_status: 'Pending',
          reason: 'Open conflict requires review.',
        },
        {
          requirement_id: 'REQ-11',
          title: 'Loyalty Points',
          state: 'Confirmed',
          approval_status: 'Pending',
          reason: 'Requirement is Confirmed / Pending',
        },
      ],
      markdown_document: '# E-Commerce Integrity Test — Approved Project Brief',
    },
    bqs: {
      total_score: 65,
      components: [],
      guardrail_note:
        'High BQS measures brief completeness and evidence traceability — NOT client approval or guaranteed project success.',
    },
    assumption_meter: {
      unconfirmed_percentage: 40,
      confirmed_percentage: 60,
      unresolved_count: 5,
      total_count: 7,
      high_blocking_unresolved: ['REQ-07'],
    },
    replay_version: snapshotVersion ?? project.version,
    project_context: project,
  };
}

function renderBrief() {
  return render(
    <ProjectProvider>
      <MemoryRouter initialEntries={['/brief']}>
        <BriefPage />
      </MemoryRouter>
    </ProjectProvider>
  );
}

function renderReplay() {
  return render(
    <ProjectProvider>
      <MemoryRouter initialEntries={['/replay']}>
        <ReplayPage />
      </MemoryRouter>
    </ProjectProvider>
  );
}

describe('Approved Brief and Decision Replay status consistency', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.clearAllMocks();
    const project = makeProject();
    window.localStorage.setItem('briefready.projects.v1', JSON.stringify([project]));
    window.localStorage.setItem('briefready.active_project_id.v1', project.project_id);
    mockedClient.fetchHealth.mockResolvedValue({
      status: 'ok',
      service: 'briefready-backend',
      version: '1.0.0',
      gemini_configured: true,
      gemini_model: 'gemini-2.5-flash',
    });
    mockedClient.fetchApprovedBrief.mockImplementation(async (payload) => {
      const ctx = payload.project_context;
      return makeBriefResponse(ctx, payload.snapshot_version ?? undefined);
    });
  });

  it('shows REQ-08 as Confirmed + Needs Clarification under the Needs Clarification group', async () => {
    renderBrief();

    await waitFor(() => {
      expect(
        screen.getByText(/Open Questions — Not Yet Approved \(5\)/i)
      ).toBeInTheDocument();
    });

    const req08Summary = screen.getByText('REQ-08').closest('summary') as HTMLElement;
    expect(within(req08Summary).getByText('Confirmed')).toBeInTheDocument();
    expect(within(req08Summary).getByText('Needs Clarification')).toBeInTheDocument();

    const clarificationGroup = screen
      .getByRole('heading', { name: /Needs Clarification \(1\)/i })
      .closest('div.rounded-lg') as HTMLElement;
    expect(within(clarificationGroup).getByText('REQ-08')).toBeInTheDocument();
    expect(within(clarificationGroup).getByText('Place Orders')).toBeInTheDocument();

    const unclearGroup = screen
      .getByRole('heading', { name: /Unclear \(1\)/i })
      .closest('div.rounded-lg') as HTMLElement;
    expect(within(unclearGroup).getByText('REQ-07')).toBeInTheDocument();
    const req07Summary = screen.getByText('REQ-07').closest('summary') as HTMLElement;
    expect(within(req07Summary).getByText('Unclear')).toBeInTheDocument();
    expect(within(req07Summary).getByText('Needs Clarification')).toBeInTheDocument();

    const missingGroup = screen
      .getByRole('heading', { name: /Missing \(1\)/i })
      .closest('div.rounded-lg') as HTMLElement;
    expect(within(missingGroup).getByText('REQ-09')).toBeInTheDocument();
    const req09Summary = screen.getByText('REQ-09').closest('summary') as HTMLElement;
    expect(within(req09Summary).getByText('Missing')).toBeInTheDocument();
    expect(within(req09Summary).getByText('Pending Approval')).toBeInTheDocument();

    const conflictGroup = screen
      .getByRole('heading', { name: /Conflict \(1\)/i })
      .closest('div.rounded-lg') as HTMLElement;
    expect(within(conflictGroup).getByText('REQ-10')).toBeInTheDocument();
    const req10Summary = screen.getByText('REQ-10').closest('summary') as HTMLElement;
    expect(within(req10Summary).getByText('Conflict')).toBeInTheDocument();
    expect(within(req10Summary).getByText('Pending Approval')).toBeInTheDocument();

    const pendingGroup = screen
      .getByRole('heading', { name: /Pending Approval \(1\)/i })
      .closest('div.rounded-lg') as HTMLElement;
    expect(within(pendingGroup).getByText('REQ-11')).toBeInTheDocument();
    const req11Summary = screen.getByText('REQ-11').closest('summary') as HTMLElement;
    expect(within(req11Summary).getByText('Confirmed')).toBeInTheDocument();
    expect(within(req11Summary).getByText('Pending Approval')).toBeInTheDocument();

    expect(screen.queryByRole('heading', { name: /Other Pending/i })).not.toBeInTheDocument();
    for (const id of ['REQ-07', 'REQ-08', 'REQ-09', 'REQ-10', 'REQ-11']) {
      expect(screen.getByText(id)).toBeInTheDocument();
    }
  });

  it('keeps Brief and Replay statuses consistent and preserves historical snapshot display', async () => {
    const user = userEvent.setup();
    const projectBefore = makeProject();

    const brief = renderBrief();
    await waitFor(() => {
      expect(screen.getByText('REQ-08')).toBeInTheDocument();
    });
    const briefSummary = screen.getByText('REQ-08').closest('summary') as HTMLElement;
    expect(within(briefSummary).getByText('Confirmed')).toBeInTheDocument();
    expect(within(briefSummary).getByText('Needs Clarification')).toBeInTheDocument();
    brief.unmount();

    renderReplay();
    await waitFor(() => {
      expect(screen.getByText(/Snapshot State at v3/i)).toBeInTheDocument();
    });
    const replayV3Row = screen.getByText('REQ-08').closest('div.rounded-lg') as HTMLElement;
    expect(within(replayV3Row).getByText('Confirmed')).toBeInTheDocument();
    expect(within(replayV3Row).getByText('Needs Clarification')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Version v2/i }));
    await waitFor(() => {
      expect(screen.getByText(/Snapshot State at v2/i)).toBeInTheDocument();
    });
    const replayV2Row = screen.getByText('REQ-08').closest('div.rounded-lg') as HTMLElement;
    expect(within(replayV2Row).getByText('Confirmed')).toBeInTheDocument();
    expect(within(replayV2Row).getByText('Approved')).toBeInTheDocument();
    expect(within(replayV2Row).queryByText('Needs Clarification')).not.toBeInTheDocument();

    const storedProject = JSON.parse(
      window.localStorage.getItem('briefready.projects.v1') || '[]'
    )[0] as SharedProjectContext;
    const storedV2 = storedProject.snapshots.find((s) => s.version === 2)!;
    const storedV3 = storedProject.snapshots.find((s) => s.version === 3)!;
    expect(
      storedV2.requirements.find((r) => r.requirement_id === 'REQ-08')?.approval_status
    ).toBe(projectBefore.snapshots[0].requirements[1].approval_status);
    expect(
      storedV3.requirements.find((r) => r.requirement_id === 'REQ-08')?.approval_status
    ).toBe('NeedsClarification');
  });
});
