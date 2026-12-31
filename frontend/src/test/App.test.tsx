import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { ProjectProvider } from '../context/ProjectContext';
import { AppRoutes } from '../App';
import * as apiClient from '../api/client';
import { buildSeedDemoProject } from '../data/seedDemoProject';
import type { ScopeDiffLine, ScopeDiffProposal } from '../types/briefready';

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client');
  return {
    ...actual,
    fetchHealth: vi.fn(),
    analyzeRequest: vi.fn(),
    validateContext: vi.fn(),
    runReadingsEndpoint: vi.fn(),
    reconcileReply: vi.fn(),
    runDiffGate: vi.fn(),
    fetchApprovedBrief: vi.fn(),
  };
});

const mockedClient = vi.mocked(apiClient);

function renderApp(initialPath = '/') {
  return render(
    <ProjectProvider>
      <MemoryRouter initialEntries={[initialPath]}>
        <AppRoutes />
      </MemoryRouter>
    </ProjectProvider>
  );
}

function makeDiffLine(
  overrides: Partial<ScopeDiffLine> &
    Pick<ScopeDiffLine, 'requirement_id' | 'title' | 'change_type'>
): ScopeDiffLine {
  return {
    previous_text: null,
    proposed_text: null,
    previous_state: null,
    proposed_state: null,
    source_quote: '',
    quote_verified: true,
    downstream_impact: [],
    conflict_id: null,
    ...overrides,
  };
}

describe('BriefReady Frontend Application', () => {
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
    mockedClient.fetchApprovedBrief.mockImplementation(async ({ project_context }) => ({
      brief: {
        project_id: project_context.project_id,
        project_name: project_context.name,
        client_name: project_context.client_name,
        version: project_context.version,
        generated_at: new Date().toISOString(),
        is_demo: project_context.is_demo,
        overview: 'Approved Brief Overview',
        confirmed_requirements: project_context.requirements.filter(
          (r) => r.approval_status === 'Approved'
        ),
        functional_requirements: [],
        non_functional_requirements: [],
        user_roles: [],
        technical_constraints: [],
        deadlines_and_deliverables: [],
        approved_interpretations: [],
        decisions_and_rationale: project_context.decisions,
        dependencies: [],
        deliverables_checklist: [],
        unresolved_questions: [],
        markdown_document: '# Brief',
      },
      bqs: {
        total_score: 68.5,
        components: [
          {
            name: 'Requirement Coverage',
            weight: 0.25,
            raw_score: 80,
            weighted_points: 20,
            detail: '4/5 non-missing',
          },
        ],
        guardrail_note: 'High BQS measures completeness, NOT client approval.',
      },
      assumption_meter: {
        unconfirmed_percentage: 55.0,
        confirmed_percentage: 45.0,
        unresolved_count: 3,
        total_count: 5,
        high_blocking_unresolved: ['REQ-02'],
      },
      replay_version: project_context.version,
      project_context,
    }));
  });

  it('renders dashboard and loads Seed Demo Project explicitly badged as DEMO DATA', async () => {
    const user = userEvent.setup();
    renderApp('/');
    expect(screen.getByText(/Project Decision Dashboard/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Load Seed Demo Project \(Demo Data\)/i }));
    await waitFor(() => {
      expect(screen.getByText(/SEED DEMO DATA \(NOT LIVE GEMINI\)/i)).toBeInTheDocument();
      expect(screen.getByText(/Assumption Meter/i)).toBeInTheDocument();
      expect(screen.getByText(/68.5 \/ 100/)).toBeInTheDocument();
    });
  });

  it('validates empty intake submission before calling API and executes analyze on valid input', async () => {
    const user = userEvent.setup();
    const demo = buildSeedDemoProject();
    demo.is_demo = false;
    mockedClient.analyzeRequest.mockResolvedValue({
      project_context: demo,
      extracted_count: 5,
      unverified_quote_count: 0,
      warnings: [],
      bqs: { total_score: 50, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 60,
        confirmed_percentage: 40,
        unresolved_count: 3,
        total_count: 5,
        high_blocking_unresolved: [],
      },
    });

    renderApp('/intake');
    await user.click(screen.getByRole('button', { name: /Run M1 Extraction/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/EMPTY_INPUT/);

    await user.click(screen.getByRole('button', { name: /Insert Sample Client Text/i }));
    await user.click(screen.getByRole('button', { name: /Run M1 Extraction/i }));

    await waitFor(() => {
      expect(mockedClient.analyzeRequest).toHaveBeenCalledTimes(1);
    });
  });

  it('handles Two Readings selection and Scope Diff approval gate calls cleanly', async () => {
    const user = userEvent.setup();
    const demo = buildSeedDemoProject();
    window.localStorage.setItem('briefready.projects.v1', JSON.stringify([demo]));
    window.localStorage.setItem('briefready.active_project_id.v1', demo.project_id);

    mockedClient.runReadingsEndpoint.mockResolvedValue({
      project_context: { ...demo, version: 3 },
      interpretation: { ...demo.interpretations[0], review_status: 'SelectedA' },
      decision_evaluation: demo.comparisons[0],
      bqs: { total_score: 75, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 40,
        confirmed_percentage: 60,
        unresolved_count: 2,
        total_count: 5,
        high_blocking_unresolved: [],
      },
    });

    renderApp('/readings');
    await user.click(screen.getByRole('button', { name: /Select Reading A/i }));
    await waitFor(() => {
      expect(mockedClient.runReadingsEndpoint).toHaveBeenCalledWith(
        expect.objectContaining({
          action: 'decide',
          requirement_id: 'REQ-02',
          human_decision: expect.objectContaining({ selected_option: 'SelectedA' }),
        })
      );
    });

    const stagedDiff = {
      diff_id: 'DIFF-04',
      base_version: 3,
      proposed_version: 4,
      created_at: new Date().toISOString(),
      source_input_id: 'IN-02',
      workflow_stage: 'DiffGenerated',
      lines: [
        {
          requirement_id: 'REQ-01',
          title: 'Storefront',
          change_type: 'modified' as const,
          previous_text: 'Old',
          proposed_text: 'New',
          previous_state: 'Confirmed' as const,
          proposed_state: 'Confirmed' as const,
          source_quote: 'modern e-commerce website',
          quote_verified: true,
          downstream_impact: [],
          conflict_id: null,
        },
      ],
      summary: { added: 0, modified: 1, removed: 0, conflicting: 0, unchanged: 0 },
      proposed_requirements: demo.requirements,
      clarification_note: null,
    };

    mockedClient.runDiffGate.mockResolvedValue({
      project_context: { ...demo, version: 4, pending_diff: stagedDiff },
      scope_diff: stagedDiff,
      snapshot_created: null,
      bqs: { total_score: 80, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 30,
        confirmed_percentage: 70,
        unresolved_count: 1,
        total_count: 5,
        high_blocking_unresolved: [],
      },
    });

    await user.click(screen.getByRole('link', { name: /Scope Diff & Approval/i }));
    await user.click(screen.getByRole('button', { name: /Compute \/ Refresh Scope Diff/i }));
    await waitFor(() => {
      expect(screen.getByText(/^DIFF-04$/i)).toBeInTheDocument();
      expect(screen.getByText(/Source Verified/)).toBeInTheDocument();
    });
  });

  it('restores pending diff selections after reload, warns when none selected, and blocks empty merges', async () => {
    const user = userEvent.setup();
    const demo = buildSeedDemoProject();
    const pendingDiff: ScopeDiffProposal = {
      diff_id: 'DIFF-07',
      base_version: 2,
      proposed_version: 3,
      created_at: new Date().toISOString(),
      source_input_id: 'IN-02',
      workflow_stage: 'InReview',
      lines: [
        makeDiffLine({
          requirement_id: 'REQ-01',
          title: 'Storefront',
          change_type: 'modified',
          previous_text: 'Old storefront',
          proposed_text: 'New storefront',
          previous_state: 'Confirmed',
          proposed_state: 'Confirmed',
          source_quote: 'modern e-commerce website',
        }),
        makeDiffLine({
          requirement_id: 'REQ-02',
          title: 'Checkout',
          change_type: 'conflicting',
          previous_text: 'Guest checkout',
          proposed_text: 'Account checkout',
          previous_state: 'Confirmed',
          proposed_state: 'Conflict',
          source_quote: 'simple checkout process',
          conflict_id: 'CONF-01',
        }),
        makeDiffLine({
          requirement_id: 'REQ-05',
          title: 'Performance',
          change_type: 'unchanged',
          previous_text: 'Fast delivery',
          proposed_text: 'Fast delivery',
          previous_state: 'Confirmed',
          proposed_state: 'Confirmed',
          source_quote: 'fast delivery',
        }),
      ],
      summary: { added: 0, modified: 1, removed: 0, conflicting: 1, unchanged: 1 },
      proposed_requirements: demo.requirements,
      clarification_note: null,
    };
    demo.pending_diff = pendingDiff;
    window.localStorage.setItem('briefready.projects.v1', JSON.stringify([demo]));
    window.localStorage.setItem('briefready.active_project_id.v1', demo.project_id);

    renderApp('/diff');

    await waitFor(() => {
      expect(screen.getByLabelText('Select REQ-01')).toBeChecked();
    });
    expect(screen.queryByLabelText('Select REQ-02')).not.toBeInTheDocument();
    expect(screen.getByText(/1 of 1 staged change\(s\) selected for approval/i)).toBeInTheDocument();
    const mergeButton = screen.getByRole('button', { name: /^Approve Merge$/i });
    expect(mergeButton).not.toBeDisabled();

    await user.click(screen.getByLabelText('Select REQ-01'));
    await waitFor(() => {
      expect(screen.getByLabelText('Select REQ-01')).not.toBeChecked();
    });
    expect(screen.getByText(/No changes selected/i)).toBeInTheDocument();
    expect(mergeButton).toBeDisabled();

    await user.click(mergeButton);
    expect(mockedClient.runDiffGate).not.toHaveBeenCalled();
  });

  it('preserves unselected staged changes after a partial merge and re-selects remaining work', async () => {
    const user = userEvent.setup();
    const demo = buildSeedDemoProject();
    const pendingDiff: ScopeDiffProposal = {
      diff_id: 'DIFF-08',
      base_version: 2,
      proposed_version: 3,
      created_at: new Date().toISOString(),
      source_input_id: 'IN-02',
      workflow_stage: 'InReview',
      lines: [
        makeDiffLine({
          requirement_id: 'REQ-01',
          title: 'Storefront',
          change_type: 'modified',
          previous_text: 'Old storefront',
          proposed_text: 'New storefront',
          previous_state: 'Confirmed',
          proposed_state: 'Confirmed',
          source_quote: 'modern e-commerce website',
        }),
        makeDiffLine({
          requirement_id: 'REQ-04',
          title: 'Email order receipts',
          change_type: 'added',
          proposed_text: 'Send email order receipts after purchase.',
          proposed_state: 'Confirmed',
          source_quote: 'email order receipts',
        }),
      ],
      summary: { added: 1, modified: 1, removed: 0, conflicting: 0, unchanged: 0 },
      proposed_requirements: demo.requirements,
      clarification_note: null,
    };
    demo.pending_diff = pendingDiff;
    window.localStorage.setItem('briefready.projects.v1', JSON.stringify([demo]));
    window.localStorage.setItem('briefready.active_project_id.v1', demo.project_id);

    const remainingDiff: ScopeDiffProposal = {
      diff_id: 'DIFF-09',
      base_version: 3,
      proposed_version: 4,
      created_at: new Date().toISOString(),
      source_input_id: 'IN-02',
      workflow_stage: 'DiffGenerated',
      lines: [
        makeDiffLine({
          requirement_id: 'REQ-04',
          title: 'Email order receipts',
          change_type: 'added',
          proposed_text: 'Send email order receipts after purchase.',
          proposed_state: 'Confirmed',
          source_quote: 'email order receipts',
        }),
        makeDiffLine({
          requirement_id: 'REQ-01',
          title: 'Storefront',
          change_type: 'unchanged',
          previous_text: 'New storefront',
          proposed_text: 'New storefront',
          previous_state: 'Confirmed',
          proposed_state: 'Confirmed',
          source_quote: 'modern e-commerce website',
        }),
      ],
      summary: { added: 1, modified: 0, removed: 0, conflicting: 0, unchanged: 1 },
      proposed_requirements: demo.requirements,
      clarification_note: null,
    };

    mockedClient.runDiffGate.mockResolvedValue({
      project_context: { ...demo, version: 3, pending_diff: remainingDiff },
      scope_diff: { ...pendingDiff, workflow_stage: 'Merged', proposed_version: 3 },
      snapshot_created: {
        version: 3,
        timestamp: new Date().toISOString(),
        trigger_action: 'M5_APPROVE_MERGE',
        summary: 'Merged partial changes',
        requirements: demo.requirements,
        interpretations: demo.interpretations,
        decisions: [],
        conflicts: [],
        bqs_score: 70,
        assumption_unconfirmed_pct: 40,
      },
      bqs: { total_score: 70, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 40,
        confirmed_percentage: 60,
        unresolved_count: 2,
        total_count: 5,
        high_blocking_unresolved: [],
      },
    });

    renderApp('/diff');
    await waitFor(() => {
      expect(screen.getByLabelText('Select REQ-04')).toBeChecked();
    });

    await user.click(screen.getByLabelText('Select REQ-04'));
    await waitFor(() => {
      expect(screen.getByLabelText('Select REQ-04')).not.toBeChecked();
    });

    await user.click(screen.getByRole('button', { name: /^Approve Merge$/i }));
    await waitFor(() => {
      expect(mockedClient.runDiffGate).toHaveBeenCalledWith(
        expect.objectContaining({
          action: 'apply_gate',
          gate_decision: expect.objectContaining({
            action: 'ApproveMerge',
            approved_req_ids: ['REQ-01'],
          }),
        })
      );
      expect(screen.getByText(/Unselected staged changes remain pending review/i)).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(screen.getByLabelText('Select REQ-04')).toBeChecked();
    });
    expect(screen.getByText(/^DIFF-09$/i)).toBeInTheDocument();
  });
});
