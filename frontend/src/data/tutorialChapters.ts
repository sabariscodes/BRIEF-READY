export type TutorialPageId =
  | 'dashboard'
  | 'requirements'
  | 'two-readings'
  | 'changes-diff'
  | 'decision-replay'
  | 'approved-brief';

export interface TutorialLink {
  to: string;
  label: string;
}

export interface TutorialExample {
  title: string;
  body: string;
}

export interface TutorialPageGuide {
  id: TutorialPageId;
  pageName: string;
  description: string;
  overview: string;
  points: string[];
  example: TutorialExample;
  links: TutorialLink[];
  stateLegend?: boolean;
}

export const TUTORIAL_PAGES: TutorialPageGuide[] = [
  {
    id: 'dashboard',
    pageName: 'Dashboard',
    description: 'See your project overview, status, and next steps.',
    overview:
      'Start here to understand where your active project stands and what to do next.',
    points: [
      'Check counts for requirements, open conflicts, and pending approvals.',
      'Select a project in the sidebar or click New Client Request to create one.',
      'Use Next Steps to jump into the workflow, or Load Demo Project to try sample data.',
      'Read the Assumption Meter, BQS score, and Recent Activity to see project health.',
    ],
    example: {
      title: 'Acme Retail snapshot',
      body: 'The Dashboard shows 5 requirements: 2 Confirmed, 2 Unclear, 1 Missing, and 0 open conflicts.',
    },
    links: [
      { to: '/', label: 'Open Dashboard' },
      { to: '/intake', label: 'Create a Project' },
    ],
  },
  {
    id: 'requirements',
    pageName: 'Requirements',
    description: 'Add client requirements, check their state, and verify quotes.',
    overview:
      'The Requirements page lists every extracted requirement with its status and supporting evidence.',
    points: [
      'Add new requests from Intake or the New Client Request button on the Dashboard.',
      'Confirmed is clear, Unclear is vague, Missing is left out, and Conflict clashes with approved scope.',
      'Check the source quote on every card to see where the requirement came from.',
      'Use Check Quotes & Links to validate evidence, and filter by state to focus.',
    ],
    example: {
      title: 'REQ-02 from Acme Retail',
      body: 'REQ-02 "Simple checkout process" is marked Unclear because "simple" is vague, and its quote is verified.',
    },
    stateLegend: true,
    links: [
      { to: '/analysis', label: 'Open Requirements' },
      { to: '/intake', label: 'Open Intake' },
    ],
  },
  {
    id: 'two-readings',
    pageName: 'Two Readings',
    description: 'Compare two interpretations of a vague requirement.',
    overview:
      'Two Readings turns an unclear requirement into two concrete options you can compare.',
    points: [
      'Pick an Unclear requirement and click Generate Two Readings.',
      'Compare Reading A and Reading B: functionality, inclusions, exclusions, and assumptions.',
      'Review calculated scope impact for screens, tables, dependencies, and downstream items.',
      'Choose Reading A, Reading B, both, a custom option, or request clarification.',
    ],
    example: {
      title: 'REQ-02 checkout options',
      body: 'Reading A guest checkout uses 2 screens. Reading B account-based checkout adds 8 screens and 5 tables.',
    },
    links: [
      { to: '/readings', label: 'Open Two Readings' },
      { to: '/decisions', label: 'Open Decision Support' },
    ],
  },
  {
    id: 'changes-diff',
    pageName: 'Changes & Diff',
    description: 'Handle client replies, conflicts, and scope changes.',
    overview:
      'Changes & Diff keeps approved scope safe while new client messages are reviewed.',
    points: [
      'Paste a new client message in Client Reply and click Check Reply for Changes.',
      'Resolve Conflict Cards when a new request clashes with already-approved scope.',
      'Review Scope Diff to see added, modified, removed, and conflicting items.',
      'Select only the changes you want and use the approval gate to merge them.',
    ],
    example: {
      title: 'Client asks for order history',
      body: 'BriefReady flags a conflict with guest checkout and adds the proposed change to Scope Diff for review.',
    },
    links: [
      { to: '/diff', label: 'Open Scope Diff' },
      { to: '/updates', label: 'Open Client Reply' },
      { to: '/conflicts', label: 'Open Conflict Cards' },
    ],
  },
  {
    id: 'decision-replay',
    pageName: 'Decision Replay',
    description: 'Review project versions and see how requirements changed.',
    overview:
      'Decision Replay shows the approved scope and decisions saved at each project version.',
    points: [
      'Pick a version from the Snapshot Timeline.',
      'See the requirements, decisions, and conflicts recorded at that version.',
      'Compare versions to understand what changed and why.',
      'Historical snapshots stay intact and are never rewritten.',
    ],
    example: {
      title: 'Compare v1 and v3',
      body: 'Select v1 Initial Intake and then v3 Changes Merged to see the requirement decisions recorded between them.',
    },
    links: [{ to: '/replay', label: 'Open Decision Replay' }],
  },
  {
    id: 'approved-brief',
    pageName: 'Approved Brief',
    description: 'Review the final approved scope and open questions.',
    overview:
      'The Approved Brief contains only human-approved requirements and decisions.',
    points: [
      'Review confirmed requirements grouped by type, roles, constraints, and deliverables.',
      'Read approved readings and decisions together with their rationale.',
      'Check Unresolved Questions & Pending Risks so unapproved items stay visible.',
      'Copy or download the brief as Markdown when it is ready to share.',
    ],
    example: {
      title: 'Pending items stay separate',
      body: 'Pending REQ-02 appears under Unresolved Questions, not in confirmed scope, until a human approves it.',
    },
    links: [{ to: '/brief', label: 'Open Approved Brief' }],
  },
];
