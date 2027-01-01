import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { ProjectProvider } from '../context/ProjectContext';
import { AnalysisPage } from '../pages/AnalysisPage';
import { ScopeDiffPage } from '../pages/ScopeDiffPage';
import * as apiClient from '../api/client';
import { buildSeedDemoProject } from '../data/seedDemoProject';
import type {
  DiffResponse,
  RequirementNode,
  ScopeDiffLine,
  ScopeDiffProposal,
  SharedProjectContext,
} from '../types/briefready';

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client');
  return {
    ...actual,
    fetchHealth: vi.fn(),
    fetchApprovedBrief: vi.fn(),
    runDiffGate: vi.fn(),
  };
});

const mockedClient = vi.mocked(apiClient);

const FOLLOWUP_QUOTE =
  'The website must allow customers to register, sign in, and manage their accounts, including guest checkout.';
const RETENTION_QUOTE = 'The system must define how long customer and order data is retained.';
const CLOUD_QUOTE = 'The website must support deployment on a cloud hosting platform.';
const REQ08_DESCRIPTION = 'Guest checkout and account rules are omitted.';

function makeReq(
  overrides: Partial<RequirementNode> & Pick<RequirementNode, 'requirement_id' | 'title'>
): RequirementNode {
  return {
    description: '',
    category: 'functional',
    source_quote: '',
    additional_evidence: [],
    source_input_id: 'IN-01',
    state: 'Unclear',
    approval_status: 'Pending',
    depends_on: [],
    implied_screens: 0,
    implied_tables: 0,
    version: 1,
    history: [],
    quote_verified: true,
    review_flagged: false,
    verification_note: null,
    ambiguous_terms: [],
    ...overrides,
  };
}

function makeLine(
  requirementId: string,
  title: string,
  changeType: ScopeDiffLine['change_type'],
  overrides: Partial<ScopeDiffLine> = {}
): ScopeDiffLine {
  return {
    requirement_id: requirementId,
    title,
    change_type: changeType,
    previous_text: null,
    proposed_text: null,
    previous_state: null,
    proposed_state: null,
    source_quote: '',
    quote_verified: true,
    downstream_impact: [],
    conflict_id: null,
    change_reason: null,
    ...overrides,
  };
}

function buildClarificationFixture() {
  const req08 = makeReq({
    requirement_id: 'REQ-08',
    title: 'Guest vs Account Checkout Rules',
    description: REQ08_DESCRIPTION,
    category: 'role',
    source_quote: '',
    state: 'Missing',
    approval_status: 'Pending',
    quote_verified: false,
    review_flagged: true,
    verification_note:
      'Omitted in original client text (Missing requirement); requires client confirmation.',
  });
  const req13 = makeReq({
    requirement_id: 'REQ-13',
    title: 'Data Retention Policy',
    description: 'Define how long customer and order data is retained.',
    source_quote: RETENTION_QUOTE,
    state: 'Unclear',
    approval_status: 'Pending',
  });
  const req15 = makeReq({
    requirement_id: 'REQ-15',
    title: 'Cloud Hosting Platform Deployment',
    description: 'The website must support deployment on a cloud hosting platform.',
    source_quote: CLOUD_QUOTE,
    state: 'Unclear',
    approval_status: 'Pending',
  });

  const staged08: RequirementNode = {
    ...req08,
    description:
      'Customers can register, sign in, and manage accounts, including guest checkout.',
    source_quote: FOLLOWUP_QUOTE,
    quote_verified: true,
    state: 'Unclear',
  };

  const diff: ScopeDiffProposal = {
    diff_id: 'DIFF-02',
    base_version: 1,
    proposed_version: 2,
    created_at: new Date().toISOString(),
    source_input_id: 'IN-02',
    workflow_stage: 'DiffGenerated',
    lines: [
      makeLine('REQ-08', req08.title, 'modified', {
        previous_text: REQ08_DESCRIPTION,
        proposed_text: staged08.description,
        previous_state: 'Missing',
        proposed_state: 'Unclear',
        source_quote: FOLLOWUP_QUOTE,
        quote_verified: true,
        change_reason:
          'Verified new client evidence updates a previously Missing requirement; human approval required.',
      }),
      makeLine('REQ-13', req13.title, 'added', {
        proposed_text: req13.description,
        proposed_state: 'Unclear',
        source_quote: RETENTION_QUOTE,
        quote_verified: true,
        change_reason: 'New requirement not present in base v1 snapshot.',
      }),
      makeLine('REQ-15', req15.title, 'added', {
        proposed_text: req15.description,
        proposed_state: 'Unclear',
        source_quote: CLOUD_QUOTE,
        quote_verified: true,
        change_reason: 'New requirement not present in base v1 snapshot.',
      }),
    ],
    summary: { added: 2, modified: 1, removed: 0, conflicting: 0, unchanged: 0 },
    proposed_requirements: [staged08, req13, req15],
    clarification_note: null,
  };

  const project = buildSeedDemoProject();
  project.project_id = 'clarification-evidence-test';
  project.name = 'Duplicate Detection Test 4 - Retest';
  project.version = 1;
  project.requirements = [req08, req13, req15];
  project.conflicts = [];
  project.pending_diff = diff;
  return { project, diff, req08, req13, req15 };
}

function renderScopeDiff(project: SharedProjectContext) {
  window.localStorage.setItem('briefready.projects.v1', JSON.stringify([project]));
  window.localStorage.setItem('briefready.active_project_id.v1', project.project_id);
  return render(
    <ProjectProvider>
      <MemoryRouter initialEntries={['/diff']}>
        <ScopeDiffPage />
      </MemoryRouter>
    </ProjectProvider>
  );
}

function readStoredProject(projectId: string): SharedProjectContext {
  const raw = window.localStorage.getItem('briefready.projects.v1');
  const projects = raw ? (JSON.parse(raw) as SharedProjectContext[]) : [];
  const found = projects.find((p) => p.project_id === projectId);
  if (!found) throw new Error('Stored project not found');
  return found;
}

describe('Additional evidence persistence after RequestClarification', () => {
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
  });

  it('persists REQ-08 follow-up evidence through clarification and page reload without touching REQ-13/15', async () => {
    const { project, diff, req08, req13, req15 } = buildClarificationFixture();
    const updatedProject: SharedProjectContext = {
      ...project,
      requirements: [
        {
          ...req08,
          approval_status: 'NeedsClarification',
          additional_evidence: [FOLLOWUP_QUOTE],
        },
        req13,
        req15,
      ],
      pending_diff: {
        ...diff,
        workflow_stage: 'ClarificationRequested',
      },
    };
    mockedClient.fetchApprovedBrief.mockResolvedValue({
      brief: {} as never,
      bqs: { total_score: 60, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 40,
        confirmed_percentage: 60,
        unresolved_count: 2,
        total_count: 5,
        high_blocking_unresolved: [],
      },
      replay_version: 1,
      project_context: updatedProject,
    });
    const gateResponse: DiffResponse = {
      project_context: updatedProject,
      scope_diff: updatedProject.pending_diff!,
      snapshot_created: null,
      bqs: { total_score: 60, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 40,
        confirmed_percentage: 60,
        unresolved_count: 2,
        total_count: 5,
        high_blocking_unresolved: [],
      },
    };
    mockedClient.runDiffGate.mockResolvedValue(gateResponse);

    const user = userEvent.setup();
    const scopeRender = renderScopeDiff(project);

    await waitFor(() => {
      expect(screen.getByText('REQ-08')).toBeInTheDocument();
    });
    await user.click(screen.getByRole('button', { name: /Request Clarification/i }));

    await waitFor(() => {
      expect(mockedClient.runDiffGate).toHaveBeenCalledWith(
        expect.objectContaining({
          action: 'apply_gate',
          gate_decision: expect.objectContaining({ action: 'RequestClarification' }),
        })
      );
    });
    expect(mockedClient.runDiffGate.mock.calls[0][0].gate_decision?.approved_req_ids).toContain(
      'REQ-08'
    );

    await waitFor(() => {
      const stored = readStoredProject(project.project_id);
      const stored08 = stored.requirements.find((r) => r.requirement_id === 'REQ-08');
      expect(stored08?.additional_evidence).toEqual([FOLLOWUP_QUOTE]);
    });

    const stored = readStoredProject(project.project_id);
    const stored08 = stored.requirements.find((r) => r.requirement_id === 'REQ-08')!;
    expect(stored08.requirement_id).toBe('REQ-08');
    expect(stored08.title).toBe('Guest vs Account Checkout Rules');
    expect(stored08.description).toBe(REQ08_DESCRIPTION);
    expect(stored08.source_quote).toBe('');
    expect(stored08.state).toBe('Missing');
    expect(stored08.approval_status).toBe('NeedsClarification');
    expect(stored08.additional_evidence).toEqual([FOLLOWUP_QUOTE]);
    expect(stored08.verification_note).toBe(
      'Omitted in original client text (Missing requirement); requires client confirmation.'
    );

    const stored13 = stored.requirements.find((r) => r.requirement_id === 'REQ-13')!;
    const stored15 = stored.requirements.find((r) => r.requirement_id === 'REQ-15')!;
    expect(stored13.state).toBe('Unclear');
    expect(stored13.approval_status).toBe('Pending');
    expect(stored13.additional_evidence).toEqual([]);
    expect(stored15.state).toBe('Unclear');
    expect(stored15.approval_status).toBe('Pending');
    expect(stored15.additional_evidence).toEqual([]);

    const storedPending = stored.pending_diff!;
    expect(storedPending.workflow_stage).toBe('ClarificationRequested');
    const line13 = storedPending.lines.find((l) => l.requirement_id === 'REQ-13')!;
    const line15 = storedPending.lines.find((l) => l.requirement_id === 'REQ-15')!;
    expect(line13.change_type).toBe('added');
    expect(line13.source_quote).toBe(RETENTION_QUOTE);
    expect(line13.proposed_state).toBe('Unclear');
    expect(line15.change_type).toBe('added');
    expect(line15.source_quote).toBe(CLOUD_QUOTE);
    expect(line15.proposed_state).toBe('Unclear');
    const proposed13 = storedPending.proposed_requirements.find(
      (r) => r.requirement_id === 'REQ-13'
    )!;
    const proposed15 = storedPending.proposed_requirements.find(
      (r) => r.requirement_id === 'REQ-15'
    )!;
    expect(proposed13.source_quote).toBe(RETENTION_QUOTE);
    expect(proposed15.source_quote).toBe(CLOUD_QUOTE);

    // Simulate a full page reload: a fresh provider reads the stored project.
    scopeRender.unmount();
    render(
      <ProjectProvider>
        <MemoryRouter initialEntries={['/analysis']}>
          <AnalysisPage />
        </MemoryRouter>
      </ProjectProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Guest vs Account Checkout Rules')).toBeInTheDocument();
    });
    expect(screen.getByText(REQ08_DESCRIPTION)).toBeInTheDocument();
    expect(screen.getByText('Not mentioned')).toBeInTheDocument();
    expect(screen.getByText('Missing')).toBeInTheDocument();
    expect(screen.getByText('Additional Evidence (1)')).toBeInTheDocument();
    expect(screen.getByText(/"The website must allow customers to register, sign in/)).toBeInTheDocument();
  });
});
