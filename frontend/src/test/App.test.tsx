import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { ProjectProvider } from '../context/ProjectContext';
import { AppRoutes } from '../App';
import * as apiClient from '../api/client';
import { buildSeedDemoProject } from '../data/seedDemoProject';
import type {
  ReadingsResponse,
  ScopeDiffLine,
  ScopeDiffProposal,
} from '../types/briefready';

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
    const primaryNav = screen.getByRole('navigation', { name: /Primary Navigation/i });
    expect(within(primaryNav).getAllByRole('link')).toHaveLength(7);
    expect(within(primaryNav).getByRole('link', { name: /Tutorial/i })).toHaveAttribute(
      'href',
      '/tutorial'
    );
    expect(screen.getByText(/Project Decision Dashboard/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Load Seed Demo Project \(Demo Data\)/i }));
    await waitFor(() => {
      expect(screen.getByText(/SEED DEMO DATA \(NOT LIVE AI\)/i)).toBeInTheDocument();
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
    await user.click(screen.getByRole('button', { name: /Extract Requirements/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/EMPTY_INPUT/);

    await user.click(screen.getByRole('button', { name: /Insert Sample Client Text/i }));
    await user.click(screen.getByRole('button', { name: /Extract Requirements/i }));

    await waitFor(() => {
      expect(mockedClient.analyzeRequest).toHaveBeenCalledTimes(1);
    });
  });

  it('shows stale-context warning next to approved REQ-02 and separates clarification requests in the Approved Brief', async () => {
    const demo = buildSeedDemoProject();
    demo.version = 16;
    const baseInterp = demo.interpretations[0];
    const staleInterp = {
      ...baseInterp,
      review_status: 'SelectedA' as const,
      source_context_version: 5,
      decision_context_version: 6,
      source_requirement_versions: Object.fromEntries(
        demo.requirements.map((r) => [r.requirement_id, r.version])
      ),
      reading_a: {
        ...baseInterp.reading_a,
        summary:
          'Guest checkout focusing on rapid delivery within the 30-day timeline.',
      },
    };
    const deadlineReq = {
      ...demo.requirements[0],
      requirement_id: 'REQ-11',
      title: 'Delivery deadline',
      description: 'Delivery within 15 days',
      category: 'deadline' as const,
      source_quote: 'delivery within 15 days',
      state: 'Confirmed' as const,
      approval_status: 'Approved' as const,
      version: 2,
      history: [],
    };
    demo.interpretations = [staleInterp];
    demo.requirements = [...demo.requirements, deadlineReq];
    window.localStorage.setItem('briefready.projects.v1', JSON.stringify([demo]));
    window.localStorage.setItem('briefready.active_project_id.v1', demo.project_id);

    const now = new Date().toISOString();
    mockedClient.fetchApprovedBrief.mockResolvedValueOnce({
      brief: {
        project_id: demo.project_id,
        project_name: demo.name,
        client_name: demo.client_name,
        version: 16,
        generated_at: now,
        is_demo: false,
        overview: 'Approved Brief Overview',
        confirmed_requirements: demo.requirements,
        functional_requirements: [],
        non_functional_requirements: [],
        user_roles: [],
        technical_constraints: [],
        deadlines_and_deliverables: [deadlineReq],
        approved_interpretations: [staleInterp],
        decisions_and_rationale: [
          {
            decision_id: 'DEC-001',
            requirement_id: 'REQ-02',
            interpretation_id: baseInterp.interpretation_id,
            alternatives: ['Reading A', 'Reading B'],
            evaluation_results: [],
            selected_option: 'Reading A (Guest Checkout)',
            rationale: 'Use guest checkout',
            owner: 'Reviewer',
            timestamp: now,
            priority_score: 0.64,
            context_version: 6,
          },
          {
            decision_id: 'DEC-002',
            requirement_id: 'REQ-02',
            interpretation_id: baseInterp.interpretation_id,
            alternatives: ['Other', 'Unsure'],
            evaluation_results: [],
            selected_option: 'Unsure / Request Clarification',
            rationale: 'Need client clarification',
            owner: 'Reviewer',
            timestamp: now,
            priority_score: 0.64,
            context_version: 7,
          },
          {
            decision_id: 'DEC-003',
            requirement_id: 'REQ-02',
            interpretation_id: baseInterp.interpretation_id,
            alternatives: ['Other', 'Unsure'],
            evaluation_results: [],
            selected_option: 'Unsure / Request Clarification',
            rationale: 'Need client clarification',
            owner: 'Reviewer',
            timestamp: now,
            priority_score: 0.64,
            context_version: 8,
          },
        ],
        dependencies: [],
        deliverables_checklist: [],
        unresolved_questions: [],
        markdown_document: '# Brief',
      },
      bqs: { total_score: 70, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 40,
        confirmed_percentage: 60,
        unresolved_count: 2,
        total_count: 5,
        high_blocking_unresolved: [],
      },
      replay_version: 16,
      project_context: demo,
    });

    renderApp('/brief');
    await waitFor(() => {
      expect(screen.getAllByText(/Context warning:/i).length).toBeGreaterThanOrEqual(1);
    });
    expect(
      screen.getAllByText(/rapid delivery within the 30-day timeline/i).length
    ).toBeGreaterThanOrEqual(1);
    expect(
      screen.getAllByText(/Delivery within 15 days/i).length
    ).toBeGreaterThanOrEqual(1);
    expect(
      screen.getAllByText(/earlier project context/i).length
    ).toBeGreaterThanOrEqual(1);
    expect(
      screen.getAllByText(/not been rewritten or reconfirmed by the client/i).length
    ).toBeGreaterThanOrEqual(1);
    expect(
      screen.getByText(/Clarification Requests — Not Approved Interpretations \(2\)/i)
    ).toBeInTheDocument();
    expect(
      screen.getAllByText(/Unsure \/ Request Clarification/i).length
    ).toBeGreaterThanOrEqual(2);
    expect(
      screen.getByText(/Approved Reading Decisions \(1\)/i)
    ).toBeInTheDocument();
  });

  it('shows the stale-context warning inside Confirmed Scope for the actual v16 legacy REQ-02 interpretation', async () => {
    const demo = buildSeedDemoProject();
    demo.version = 16;
    const baseInterp = demo.interpretations[0];
    const now = new Date().toISOString();
    const legacyInterp = {
      ...baseInterp,
      review_status: 'SelectedA' as const,
      source_context_version: null,
      source_requirement_versions: {},
      decision_context_version: 16,
      selected_at: now,
      reading_a: {
        ...baseInterp.reading_a,
        interpretation_title: 'Minimalist Standard UI Theme',
        summary:
          'Minimalist standard UI theme focusing on rapid delivery within the 30-day timeline.',
      },
    };
    const req02 = {
      ...demo.requirements.find((r) => r.requirement_id === 'REQ-02')!,
      description: 'Minimalist Standard UI Theme approved for checkout.',
      state: 'Confirmed' as const,
      approval_status: 'Approved' as const,
      version: 3,
    };
    const deadlineReq = {
      ...demo.requirements[0],
      requirement_id: 'REQ-11',
      title: 'Delivery deadline',
      description: 'Delivery within 15 days',
      category: 'deadline' as const,
      source_quote: 'delivery within 15 days',
      state: 'Confirmed' as const,
      approval_status: 'Approved' as const,
      version: 2,
      history: [],
    };
    demo.interpretations = [legacyInterp];
    demo.requirements = [
      ...demo.requirements.map((r) => (r.requirement_id === 'REQ-02' ? req02 : r)),
      deadlineReq,
    ];
    demo.decisions = [
      {
        decision_id: 'DEC-001',
        requirement_id: 'REQ-02',
        interpretation_id: baseInterp.interpretation_id,
        alternatives: ['Reading A', 'Reading B'],
        evaluation_results: [],
        selected_option: 'Reading A (Minimalist Standard UI Theme)',
        rationale: 'Approve minimalist UI',
        owner: 'Reviewer',
        timestamp: now,
        priority_score: 0.64,
        context_version: 16,
      },
    ];
    window.localStorage.setItem('briefready.projects.v1', JSON.stringify([demo]));
    window.localStorage.setItem('briefready.active_project_id.v1', demo.project_id);

    mockedClient.fetchApprovedBrief.mockResolvedValueOnce({
      brief: {
        project_id: demo.project_id,
        project_name: demo.name,
        client_name: demo.client_name,
        version: 16,
        generated_at: now,
        is_demo: false,
        overview: 'Approved Brief Overview v16',
        confirmed_requirements: demo.requirements,
        functional_requirements: [],
        non_functional_requirements: [],
        user_roles: [],
        technical_constraints: [],
        deadlines_and_deliverables: [deadlineReq],
        approved_interpretations: [legacyInterp],
        decisions_and_rationale: demo.decisions,
        dependencies: [],
        deliverables_checklist: [],
        unresolved_questions: [],
        markdown_document: '# Brief v16',
      },
      bqs: { total_score: 70, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 40,
        confirmed_percentage: 60,
        unresolved_count: 2,
        total_count: 5,
        high_blocking_unresolved: [],
      },
      replay_version: 16,
      project_context: demo,
    });

    renderApp('/brief');
    const confirmedHeading = await screen.findByText(
      /Confirmed & Human-Approved Scope/i
    );
    const confirmedSection = confirmedHeading.parentElement!;
    const warningLabel = await within(confirmedSection).findByText(
      /Stale context warning:/i
    );
    const warningCard = warningLabel.closest('[role="status"]')!;
    expect(warningCard).toHaveTextContent(/approved under an earlier project context/i);
    expect(warningCard).toHaveTextContent(/Minimalist Standard UI Theme/i);
    expect(warningCard).toHaveTextContent(/30-day timeline/i);
    expect(warningCard).toHaveTextContent(/Delivery within 15 days/i);
    expect(warningCard).toHaveTextContent(
      /original interpretation and source quote are preserved/i
    );
    expect(warningCard).toHaveTextContent(/not (been )?rewritten or reconfirmed by the client/i);
  });

  it('warns when an approved Reading A interpretation was created in an earlier project context', async () => {
    const user = userEvent.setup();
    const demo = buildSeedDemoProject();
    demo.version = 5;
    const interp = demo.interpretations[0];
    interp.source_context_version = 2;
    interp.decision_context_version = 3;
    interp.source_requirement_versions = Object.fromEntries(
      demo.requirements.map((r) => [r.requirement_id, r.version])
    );
    interp.review_status = 'SelectedA';
    interp.reading_a.summary =
      'Guest checkout that still assumes the original 30-day delivery deadline.';
    demo.requirements = demo.requirements.map((req) =>
      req.requirement_id === 'REQ-02'
        ? {
            ...req,
            description:
              'Simple checkout process with delivery within the 15-day deadline.',
          }
        : req
    );
    window.localStorage.setItem('briefready.projects.v1', JSON.stringify([demo]));
    window.localStorage.setItem('briefready.active_project_id.v1', demo.project_id);

    renderApp('/readings');
    await waitFor(() => {
      expect(
        screen.getByText(/Approved interpretation used an earlier project context/i)
      ).toBeInTheDocument();
    });
    expect(screen.getByText(/original 30-day delivery deadline/i)).toBeInTheDocument();
    expect(screen.getByText(/15-day deadline/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Original decision context/i).length).toBeGreaterThan(0);

    await user.click(screen.getByRole('link', { name: /^Decision Support$/i }));
    await waitFor(() => {
      expect(
        screen.getByText(/Approved interpretation used an earlier project context/i)
      ).toBeInTheDocument();
    });
  });

  it('prevents repeated decision submissions and displays duplicate decision errors', async () => {
    const user = userEvent.setup();
    const demo = buildSeedDemoProject();
    window.localStorage.setItem('briefready.projects.v1', JSON.stringify([demo]));
    window.localStorage.setItem('briefready.active_project_id.v1', demo.project_id);

    let resolveRequest: (value: ReadingsResponse) => void = () => undefined;
    mockedClient.runReadingsEndpoint.mockReturnValueOnce(
      new Promise<ReadingsResponse>((resolve) => {
        resolveRequest = resolve;
      })
    );

    renderApp('/readings');
    const unsureButton = await screen.findByRole('button', {
      name: /Unsure \/ Request Clarification/i,
    });
    await user.click(unsureButton);

    await waitFor(() => {
      expect(mockedClient.runReadingsEndpoint).toHaveBeenCalledTimes(1);
    });
    expect(unsureButton).toBeDisabled();
    unsureButton.click();
    expect(mockedClient.runReadingsEndpoint).toHaveBeenCalledTimes(1);

    resolveRequest({
      project_context: { ...demo, version: 3 },
      interpretation: { ...demo.interpretations[0], review_status: 'Unsure' },
      decision_evaluation: demo.comparisons[0],
      bqs: { total_score: 60, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 50,
        confirmed_percentage: 50,
        unresolved_count: 2,
        total_count: 5,
        high_blocking_unresolved: [],
      },
    });

    await waitFor(() => {
      expect(screen.getByText(/Recorded human decision 'Unsure'/i)).toBeInTheDocument();
    });

    mockedClient.runReadingsEndpoint.mockRejectedValueOnce({
      isAxiosError: true,
      response: {
        status: 409,
        data: {
          error: {
            code: 'DUPLICATE_DECISION',
            message: 'Duplicate decision submission prevented for REQ-02.',
          },
        },
      },
    });

    await user.click(
      screen.getByRole('button', { name: /Unsure \/ Request Clarification/i })
    );
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(
        /Duplicate decision submission prevented/i
      );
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

    await user.click(screen.getByRole('link', { name: /Changes & Diff/i }));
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
