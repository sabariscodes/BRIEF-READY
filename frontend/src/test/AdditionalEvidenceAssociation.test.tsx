import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { ProjectProvider } from '../context/ProjectContext';
import { AnalysisPage } from '../pages/AnalysisPage';
import * as apiClient from '../api/client';
import { buildSeedDemoProject } from '../data/seedDemoProject';
import type { RequirementNode, SharedProjectContext } from '../types/briefready';

vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client');
  return {
    ...actual,
    fetchHealth: vi.fn(),
    fetchApprovedBrief: vi.fn(),
  };
});

const mockedClient = vi.mocked(apiClient);

const REGISTER_QUOTE = 'customers to register, sign in';
const ACCOUNT_MANAGEMENT_QUOTE = 'manage their accounts';
const GUEST_CHECKOUT_QUOTE = 'including guest checkout';
const PAYMENT_QUOTE =
  'The website should integrate a suitable online payment service to process customer transactions.';
const CATALOG_QUOTE = 'Customers should be able to browse the product catalogue.';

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

function makeProject(): SharedProjectContext {
  const project = buildSeedDemoProject();
  project.project_id = 'evidence-association-ui';
  project.name = 'Duplicate Detection Test 5 - Fresh';
  project.is_demo = false;
  project.requirements = [
    makeReq({
      requirement_id: 'REQ-02',
      title: 'Browse products',
      description: 'Customers should be able to browse the product catalogue.',
      source_quote: 'browse products',
      state: 'Confirmed',
      approval_status: 'Approved',
      additional_evidence: [CATALOG_QUOTE],
    }),
    makeReq({
      requirement_id: 'REQ-05',
      title: 'Secure Payments',
      description:
        'Secure payments integration details are unclear for customer account and guest checkout handling.',
      source_quote: 'secure payments',
      state: 'Unclear',
      approval_status: 'Pending',
      additional_evidence: [PAYMENT_QUOTE],
    }),
    makeReq({
      requirement_id: 'REQ-08',
      title: 'Guest vs account login rules',
      description: 'Guest and account login rules are omitted.',
      category: 'role',
      source_quote: '',
      state: 'Missing',
      approval_status: 'Pending',
      quote_verified: false,
      review_flagged: true,
      verification_note:
        'Omitted in original client text (Missing requirement); requires client confirmation.',
      additional_evidence: [
        REGISTER_QUOTE,
        ACCOUNT_MANAGEMENT_QUOTE,
        GUEST_CHECKOUT_QUOTE,
      ],
    }),
  ];
  project.interpretations = [];
  project.decisions = [];
  project.comparisons = [];
  project.conflicts = [];
  project.pending_diff = null;
  project.snapshots = [];
  return project;
}

describe('Requirements UI additional evidence association', () => {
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
      bqs: { total_score: 60, components: [], guardrail_note: 'Note' },
      assumption_meter: {
        unconfirmed_percentage: 40,
        confirmed_percentage: 60,
        unresolved_count: 2,
        total_count: 3,
        high_blocking_unresolved: [],
      },
      replay_version: 1,
      project_context: makeProject(),
    });
  });

  it('shows account/guest evidence only under REQ-08 and payment evidence only under REQ-05', async () => {
    const project = makeProject();
    window.localStorage.setItem('briefready.projects.v1', JSON.stringify([project]));
    window.localStorage.setItem('briefready.active_project_id.v1', project.project_id);

    render(
      <ProjectProvider>
        <MemoryRouter initialEntries={['/analysis']}>
          <AnalysisPage />
        </MemoryRouter>
      </ProjectProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('REQ-08')).toBeInTheDocument();
    });

    const req08Card = screen.getByText('REQ-08').closest('div.rounded-xl') as HTMLElement;
    expect(within(req08Card).getByText('Additional Evidence (3)')).toBeInTheDocument();
    expect(within(req08Card).getByText(/customers to register, sign in/)).toBeInTheDocument();
    expect(within(req08Card).getByText(/manage their accounts/)).toBeInTheDocument();
    expect(within(req08Card).getByText(/including guest checkout/)).toBeInTheDocument();
    expect(within(req08Card).getByText('Not mentioned')).toBeInTheDocument();
    expect(within(req08Card).queryByText(/online payment service/i)).not.toBeInTheDocument();

    const req05Card = screen.getByText('REQ-05').closest('div.rounded-xl') as HTMLElement;
    expect(within(req05Card).getByText('Additional Evidence (1)')).toBeInTheDocument();
    expect(within(req05Card).getByText(/online payment service/i)).toBeInTheDocument();
    expect(
      within(req05Card).queryByText(/customers to register, sign in/)
    ).not.toBeInTheDocument();
    expect(
      within(req05Card).queryByText(/including guest checkout/)
    ).not.toBeInTheDocument();

    const req02Card = screen.getByText('REQ-02').closest('div.rounded-xl') as HTMLElement;
    expect(within(req02Card).getByText('Additional Evidence (1)')).toBeInTheDocument();
    expect(
      within(req02Card).getByText(`"${CATALOG_QUOTE}"`)
    ).toBeInTheDocument();
  });
});
