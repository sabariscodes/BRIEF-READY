import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { ProjectProvider } from '../context/ProjectContext';
import { AppRoutes } from '../App';
import * as apiClient from '../api/client';
import { buildSeedDemoProject } from '../data/seedDemoProject';

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client');
  return {
    ...actual,
    fetchHealth: vi.fn(),
    runReadingsEndpoint: vi.fn(),
    reconcileReply: vi.fn(),
    runDiffGate: vi.fn(),
    fetchApprovedBrief: vi.fn(),
  };
});

const mockedClient = vi.mocked(apiClient);

function renderWithDemo(initialPath: string, withConflict = false) {
  const demo = buildSeedDemoProject();
  if (withConflict) {
    demo.conflicts = [
      {
        conflict_id: 'CONF-01',
        affected_requirement_ids: ['REQ-02'],
        original_approved_statement: 'Guest checkout — no login needed',
        new_client_statement: 'Customers should track their previous orders in their accounts',
        new_input_id: 'IN-02',
        new_quote_verified: true,
        conflict_explanation: 'Contradicts Guest Checkout reading.',
        downstream_impact: ['REQ-03', 'REQ-04'],
        current_version: 2,
        proposed_resolution: 'Adopt Account-Based Checkout or clarify',
        status: 'Open',
        resolution_choice: null,
        custom_merged_text: null,
        resolved_by: null,
        resolved_at: null,
      },
    ];
  }
  window.localStorage.setItem('briefready.projects.v1', JSON.stringify([demo]));
  window.localStorage.setItem('briefready.active_project_id.v1', demo.project_id);

  return render(
    <ProjectProvider>
      <MemoryRouter initialEntries={[initialPath]}>
        <AppRoutes />
      </MemoryRouter>
    </ProjectProvider>
  );
}

describe('Conflict Handling, Decision Recording & Approval Workflow', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.clearAllMocks();
    mockedClient.fetchHealth.mockResolvedValue({
      status: 'ok',
      service: 'briefready-backend',
      version: '1.0.0',
      gemini_configured: false,
      gemini_model: 'gemini-2.5-flash',
    });
    mockedClient.fetchApprovedBrief.mockImplementation(async ({ project_context }) => ({
      brief: {
        project_id: project_context.project_id,
        project_name: project_context.name,
        client_name: project_context.client_name,
        version: project_context.version,
        generated_at: new Date().toISOString(),
        is_demo: true,
        overview: 'Demo overview',
        confirmed_requirements: [],
        functional_requirements: [],
        non_functional_requirements: [],
        user_roles: [],
        technical_constraints: [],
        deadlines_and_deliverables: [],
        approved_interpretations: [],
        decisions_and_rationale: [],
        dependencies: [],
        deliverables_checklist: [],
        unresolved_questions: [],
        markdown_document: '# Brief',
      },
      bqs: { total_score: 60, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 50,
        confirmed_percentage: 50,
        unresolved_count: 2,
        total_count: 5,
        high_blocking_unresolved: [],
      },
      replay_version: project_context.version,
      project_context,
    }));
  });

  it('displays open Conflict Card preserving original v1 and resolves via ApproveMerge', async () => {
    const user = userEvent.setup();
    const resolvedDemo = buildSeedDemoProject();
    resolvedDemo.conflicts = [
      {
        conflict_id: 'CONF-01',
        affected_requirement_ids: ['REQ-02'],
        original_approved_statement: 'Guest checkout — no login needed',
        new_client_statement: 'Customers should track their previous orders in their accounts',
        new_input_id: 'IN-02',
        new_quote_verified: true,
        conflict_explanation: 'Contradicts Guest Checkout reading.',
        downstream_impact: ['REQ-03', 'REQ-04'],
        current_version: 2,
        proposed_resolution: 'Adopt Account-Based Checkout',
        status: 'Resolved',
        resolution_choice: 'AdoptNew',
        custom_merged_text: null,
        resolved_by: 'Rajeswaran D',
        resolved_at: new Date().toISOString(),
      },
    ];
    mockedClient.runDiffGate.mockResolvedValue({
      project_context: { ...resolvedDemo, version: 3 },
      scope_diff: {
        diff_id: 'DIFF-03',
        base_version: 2,
        proposed_version: 3,
        created_at: new Date().toISOString(),
        source_input_id: 'IN-02',
        workflow_stage: 'Merged',
        lines: [],
        summary: { added: 0, modified: 0, removed: 0, conflicting: 0, unchanged: 5 },
        proposed_requirements: resolvedDemo.requirements,
        clarification_note: null,
      },
      snapshot_created: {
        version: 3,
        timestamp: new Date().toISOString(),
        trigger_action: 'M5_APPROVE_MERGE',
        summary: 'Merged CONF-01',
        requirements: resolvedDemo.requirements,
        interpretations: resolvedDemo.interpretations,
        decisions: [],
        conflicts: resolvedDemo.conflicts,
        bqs_score: 72,
        assumption_unconfirmed_pct: 40,
      },
      bqs: { total_score: 72, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 40,
        confirmed_percentage: 60,
        unresolved_count: 2,
        total_count: 5,
        high_blocking_unresolved: [],
      },
    });

    renderWithDemo('/conflicts', true);
    expect(screen.getByText(/HELD OPEN \(v1 INTACT\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Guest checkout — no login needed/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Adopt New Client Scope/i }));
    await waitFor(() => {
      expect(mockedClient.runDiffGate).toHaveBeenCalledWith(
        expect.objectContaining({
          action: 'apply_gate',
          gate_decision: expect.objectContaining({
            action: 'ApproveMerge',
            conflict_resolutions: expect.arrayContaining([
              expect.objectContaining({ conflict_id: 'CONF-01', resolution: 'AdoptNew' }),
            ]),
          }),
        })
      );
      expect(screen.getByText(/^RESOLVED \(AdoptNew\)$/i)).toBeInTheDocument();
    });
  });

  it('requests clarification from an open Conflict Card and displays the resolved status', async () => {
    const user = userEvent.setup();
    const clarifiedDemo = buildSeedDemoProject();
    clarifiedDemo.conflicts = [
      {
        conflict_id: 'CONF-01',
        affected_requirement_ids: ['REQ-02'],
        original_approved_statement: 'Guest checkout — no login needed',
        new_client_statement: 'Customers should track their previous orders in their accounts',
        new_input_id: 'IN-02',
        new_quote_verified: true,
        conflict_explanation: 'Contradicts Guest Checkout reading.',
        downstream_impact: ['REQ-03', 'REQ-04'],
        current_version: 2,
        proposed_resolution: 'Adopt Account-Based Checkout or clarify',
        status: 'Resolved',
        resolution_choice: 'RequestClarification',
        custom_merged_text: null,
        resolved_by: 'Rajeswaran D',
        resolved_at: new Date().toISOString(),
      },
    ];
    mockedClient.runDiffGate.mockResolvedValue({
      project_context: { ...clarifiedDemo, pending_diff: null },
      scope_diff: {
        diff_id: 'DIFF-03',
        base_version: 2,
        proposed_version: 3,
        created_at: new Date().toISOString(),
        source_input_id: 'IN-02',
        workflow_stage: 'ClarificationRequested',
        lines: [],
        summary: { added: 0, modified: 0, removed: 0, conflicting: 0, unchanged: 5 },
        proposed_requirements: clarifiedDemo.requirements,
        clarification_note: 'Clarification requested',
      },
      snapshot_created: null,
      bqs: { total_score: 60, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 50,
        confirmed_percentage: 50,
        unresolved_count: 2,
        total_count: 5,
        high_blocking_unresolved: [],
      },
    });

    renderWithDemo('/conflicts', true);
    expect(screen.getByText(/HELD OPEN \(v1 INTACT\)/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Request Clarification/i }));
    await waitFor(() => {
      expect(mockedClient.runDiffGate).toHaveBeenCalledWith(
        expect.objectContaining({
          action: 'apply_gate',
          gate_decision: expect.objectContaining({
            action: 'RequestClarification',
            conflict_resolutions: expect.arrayContaining([
              expect.objectContaining({
                conflict_id: 'CONF-01',
                resolution: 'RequestClarification',
              }),
            ]),
          }),
        })
      );
      expect(screen.getByText(/^RESOLVED \(RequestClarification\)$/i)).toBeInTheDocument();
      expect(screen.getByText(/Conflict CONF-01 resolved \(RequestClarification\)/i)).toBeInTheDocument();
    });
  });

  it('evaluates Decision Support weights and renders Advisory recommendation', async () => {
    const user = userEvent.setup();
    const demo = buildSeedDemoProject();
    mockedClient.runReadingsEndpoint.mockResolvedValue({
      project_context: demo,
      interpretation: demo.interpretations[0],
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

    renderWithDemo('/decisions', false);
    expect(screen.getByText(/Advisory Recommendation \(Human Approval Required\)/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Re-Evaluate Weights/i }));
    await waitFor(() => {
      expect(mockedClient.runReadingsEndpoint).toHaveBeenCalledWith(
        expect.objectContaining({ action: 'evaluate', requirement_id: 'REQ-02' })
      );
    });
  });
});
