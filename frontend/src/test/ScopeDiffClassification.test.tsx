import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { ProjectProvider } from '../context/ProjectContext';
import { ScopeDiffPage } from '../pages/ScopeDiffPage';
import * as apiClient from '../api/client';
import { buildSeedDemoProject } from '../data/seedDemoProject';
import type {
  DiffResponse,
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

function makeMixedDiff(): ScopeDiffProposal {
  return {
    diff_id: 'DIFF-02',
    base_version: 1,
    proposed_version: 2,
    created_at: new Date().toISOString(),
    source_input_id: 'IN-02',
    workflow_stage: 'DiffGenerated',
    lines: [
      makeLine('REQ-01', 'Online shopping website', 'unchanged', {
        previous_text: 'Build website.',
        proposed_text: 'Build website.',
        previous_state: 'Confirmed',
        proposed_state: 'Confirmed',
        source_quote: 'online shopping website',
        quote_verified: true,
      }),
      makeLine('REQ-02', 'Browse products', 'modified', {
        previous_text: 'Customers should browse products.',
        proposed_text: 'Customers should browse products by category.',
        previous_state: 'Unclear',
        proposed_state: 'Confirmed',
        source_quote: 'browse products by category',
        quote_verified: true,
        change_reason: 'Changed: description, source quote.',
      }),
      makeLine('REQ-13', 'Data Retention Policy', 'added', {
        proposed_text: 'Define customer and order data retention.',
        proposed_state: 'Unclear',
        source_quote: 'The system must define how long customer and order data is retained.',
        quote_verified: true,
        change_reason: 'New requirement not present in base v1 snapshot.',
      }),
      makeLine('REQ-14', 'Order Conflict', 'conflicting', {
        previous_text: 'Old order behavior.',
        proposed_text: 'Customers should track orders in accounts.',
        previous_state: 'Confirmed',
        proposed_state: 'Conflict',
        source_quote: 'Customers should track orders in accounts.',
        quote_verified: false,
        downstream_impact: ['REQ-15'],
        conflict_id: 'CONF-01',
        change_reason: 'Open conflict CONF-01: Contradicts approved guest checkout.',
      }),
    ],
    summary: { added: 1, modified: 1, removed: 0, conflicting: 1, unchanged: 1 },
    proposed_requirements: [],
    clarification_note: null,
  };
}

function makeUnchangedDiff(): ScopeDiffProposal {
  return {
    diff_id: 'DIFF-02',
    base_version: 1,
    proposed_version: 2,
    created_at: new Date().toISOString(),
    source_input_id: '',
    workflow_stage: 'DiffGenerated',
    lines: [
      makeLine('REQ-01', 'Online shopping website', 'unchanged', {
        previous_text: 'Build website.',
        proposed_text: 'Build website.',
        previous_state: 'Confirmed',
        proposed_state: 'Confirmed',
        source_quote: 'online shopping website',
        quote_verified: true,
      }),
      makeLine('REQ-02', 'Browse products', 'unchanged', {
        previous_text: 'Customers should browse products.',
        proposed_text: 'Customers should browse products.',
        previous_state: 'Unclear',
        proposed_state: 'Unclear',
        source_quote: 'browse products',
        quote_verified: true,
      }),
    ],
    summary: { added: 0, modified: 0, removed: 0, conflicting: 0, unchanged: 2 },
    proposed_requirements: [],
    clarification_note: null,
  };
}

function makeProject(diff: ScopeDiffProposal | null): SharedProjectContext {
  const project = buildSeedDemoProject();
  project.project_id = 'scope-diff-test';
  project.name = 'Scope Diff Test';
  project.version = 1;
  project.conflicts = [];
  project.pending_diff = diff;
  return project;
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

describe('Scope Diff classification rendering', () => {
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
    mockedClient.fetchApprovedBrief.mockResolvedValue({
      brief: {} as never,
      bqs: {
        total_score: 60,
        components: [],
        guardrail_note: 'Note',
      },
      assumption_meter: {
        unconfirmed_percentage: 40,
        confirmed_percentage: 60,
        unresolved_count: 2,
        total_count: 5,
        high_blocking_unresolved: [],
      },
      replay_version: 1,
      project_context: makeProject(null),
    });
  });

  it('hides unchanged requirements and shows previous/proposed, reasons, verification and added/conflicting labels', async () => {
    renderScopeDiff(makeProject(makeMixedDiff()));
    await waitFor(() => {
      expect(screen.getByText('REQ-02')).toBeInTheDocument();
    });

    expect(screen.queryByText('REQ-01')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Select REQ-01')).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Select REQ-14')).not.toBeInTheDocument();

    const modifiedCard = screen.getByText('REQ-02').closest('div.rounded-xl') as HTMLElement;
    expect(within(modifiedCard).getByText('MODIFIED')).toBeInTheDocument();
    expect(within(modifiedCard).getByText('Previous:')).toBeInTheDocument();
    expect(within(modifiedCard).getByText('Proposed:')).toBeInTheDocument();
    expect(within(modifiedCard).getByText('Customers should browse products.')).toBeInTheDocument();
    expect(
      within(modifiedCard).getByText('Customers should browse products by category.')
    ).toBeInTheDocument();
    expect(within(modifiedCard).getByText('Source Verified')).toBeInTheDocument();
    expect(within(modifiedCard).getByText(/Changed: description, source quote/i)).toBeInTheDocument();
    expect(within(modifiedCard).getByLabelText('Select REQ-02')).toBeChecked();

    const addedCard = screen.getByText('REQ-13').closest('div.rounded-xl') as HTMLElement;
    expect(within(addedCard).getByText('ADDED')).toBeInTheDocument();
    expect(within(addedCard).getByText(/Proposed \(new requirement\)/i)).toBeInTheDocument();
    expect(
      within(addedCard).getByText('Define customer and order data retention.')
    ).toBeInTheDocument();
    expect(
      within(addedCard).getByText(/New requirement not present in base v1 snapshot/i)
    ).toBeInTheDocument();
    expect(within(addedCard).getByLabelText('Select REQ-13')).toBeChecked();

    const conflictCard = screen.getByText('REQ-14').closest('div.rounded-xl') as HTMLElement;
    expect(within(conflictCard).getByText('CONFLICTING')).toBeInTheDocument();
    expect(within(conflictCard).getByText('Unverified Quote')).toBeInTheDocument();
    expect(
      within(conflictCard).getByText(/Open conflict CONF-01: Contradicts approved guest checkout/i)
    ).toBeInTheDocument();
    expect(within(conflictCard).getByText(/Downstream Impact: REQ-15/i)).toBeInTheDocument();

    expect(
      screen.getByText(/2 of 2 staged change\(s\) selected for approval/i)
    ).toBeInTheDocument();
  });

  it('shows an empty state when a diff contains only unchanged requirements', async () => {
    renderScopeDiff(makeProject(makeUnchangedDiff()));
    await waitFor(() => {
      expect(screen.getByText(/No Genuine Scope Changes Detected/i)).toBeInTheDocument();
    });
    expect(
      screen.getByText(/All requirements match the base snapshot, so nothing is staged/i)
    ).toBeInTheDocument();
    expect(screen.queryByText('REQ-01')).not.toBeInTheDocument();
    expect(screen.queryByText('REQ-02')).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Select REQ-/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Approve Merge/i })).not.toBeInTheDocument();
  });

  it('shows the empty state after computing a no-change diff', async () => {
    const user = userEvent.setup();
    const project = makeProject(null);
    const unchanged = makeUnchangedDiff();
    const response = {
      project_context: { ...project, pending_diff: unchanged },
      scope_diff: unchanged,
      snapshot_created: null,
      bqs: {
        total_score: 60,
        components: [],
        guardrail_note: 'Note',
      },
      assumption_meter: {
        unconfirmed_percentage: 40,
        confirmed_percentage: 60,
        unresolved_count: 2,
        total_count: 5,
        high_blocking_unresolved: [],
      },
    } as DiffResponse;
    mockedClient.runDiffGate.mockResolvedValue(response);

    renderScopeDiff(project);
    await user.click(screen.getByRole('button', { name: /Check Pending Requirements/i }));

    await waitFor(() => {
      expect(screen.getByText(/No Genuine Scope Changes Detected/i)).toBeInTheDocument();
    });
    expect(screen.queryByLabelText(/Select REQ-/i)).not.toBeInTheDocument();
  });
});
