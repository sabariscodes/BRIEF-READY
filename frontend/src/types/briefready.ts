export type RequirementState = 'Confirmed' | 'Unclear' | 'Missing' | 'Conflict';
export type ApprovalStatus = 'Pending' | 'Approved' | 'Rejected' | 'NeedsClarification';
export type RequirementCategory =
  | 'functional'
  | 'non_functional'
  | 'role'
  | 'constraint'
  | 'deadline'
  | 'deliverable';
export type ReviewStatus =
  | 'Pending'
  | 'SelectedA'
  | 'SelectedB'
  | 'SelectedBoth'
  | 'Custom'
  | 'Unsure';
export type DiffKind = 'added' | 'modified' | 'removed' | 'unchanged' | 'conflicting';
export type GateAction = 'ApproveMerge' | 'KeepPrevious' | 'RequestClarification';
export type ConflictResolutionAction =
  | 'AdoptNew'
  | 'KeepApproved'
  | 'MergeCustom'
  | 'RequestClarification';

export interface RawClientInput {
  input_id: string;
  kind: 'intake' | 'reply';
  text: string;
  created_at: string;
}

export interface RequirementRevision {
  version: number;
  title: string;
  description: string;
  state: RequirementState;
  approval_status: ApprovalStatus;
  source_quote: string;
  quote_verified: boolean;
  changed_at: string;
  change_reason: string;
}

export interface RequirementNode {
  requirement_id: string;
  title: string;
  description: string;
  category: RequirementCategory;
  source_quote: string;
  additional_evidence?: string[];
  source_input_id: string;
  state: RequirementState;
  approval_status: ApprovalStatus;
  depends_on: string[];
  implied_screens: number;
  implied_tables: number;
  version: number;
  history: RequirementRevision[];
  quote_verified: boolean;
  review_flagged: boolean;
  verification_note: string | null;
  ambiguous_terms: string[];
}

export interface ReadingOption {
  label: 'A' | 'B';
  interpretation_title: string;
  summary: string;
  implied_functionality: string[];
  scope_inclusions: string[];
  scope_exclusions: string[];
  dependencies: string[];
  assumptions: string[];
  added_screens_delta: number;
  added_tables_delta: number;
  dependency_edges_delta: number;
}

export interface ScopeStrip {
  reading_a_screens: number;
  reading_a_tables: number;
  reading_a_dependencies: number;
  reading_b_screens: number;
  reading_b_tables: number;
  reading_b_dependencies: number;
  downstream_affected_ids: string[];
  blocking_impact_b: number;
  scope_divergence_d: number;
  priority_score_p: number;
}

export interface InterpretationRecord {
  interpretation_id: string;
  requirement_id: string;
  source_statement: string;
  reading_a: ReadingOption;
  reading_b: ReadingOption;
  scope_strip: ScopeStrip;
  review_status: ReviewStatus;
  custom_explanation: string | null;
  selected_at: string | null;
  source_context_version?: number | null;
  source_requirement_versions?: Record<string, number>;
  decision_context_version?: number | null;
}

export interface DecisionWeights {
  requirement_alignment: number;
  technical_feasibility: number;
  user_experience: number;
  dependency_impact: number;
  scalability: number;
}

export interface AlternativeComparison {
  option_key: string;
  option_label: string;
  scores: Record<string, number>;
  weighted_score: number;
  trade_off_explanation: string;
  risks: string[];
  benefits: string[];
}

export interface DecisionComparison {
  requirement_id: string;
  interpretation_id: string | null;
  priority_score: number;
  blocking_impact_b: number;
  scope_divergence_d: number;
  weights_used: Record<string, number>;
  alternatives: AlternativeComparison[];
  advisory_recommendation: string;
  advisory_rationale: string;
}

export interface DecisionRecord {
  decision_id: string;
  requirement_id: string;
  interpretation_id: string | null;
  alternatives: string[];
  evaluation_results: AlternativeComparison[];
  selected_option: string;
  rationale: string;
  owner: string;
  timestamp: string;
  priority_score: number;
  conflict_id?: string | null;
  resolution_choice?: ConflictResolutionAction | null;
  downstream_impact?: string[];
  context_version?: number | null;
}

export interface ConflictCard {
  conflict_id: string;
  affected_requirement_ids: string[];
  original_approved_statement: string;
  new_client_statement: string;
  new_input_id: string;
  new_quote_verified: boolean;
  conflict_explanation: string;
  downstream_impact: string[];
  current_version: number;
  proposed_resolution: string;
  status: 'Open' | 'Resolved';
  resolution_choice: ConflictResolutionAction | null;
  custom_merged_text: string | null;
  resolved_by: string | null;
  resolved_at: string | null;
}

export interface ScopeDiffLine {
  requirement_id: string;
  title: string;
  change_type: DiffKind;
  previous_text: string | null;
  proposed_text: string | null;
  previous_state: RequirementState | null;
  proposed_state: RequirementState | null;
  source_quote: string;
  quote_verified: boolean;
  downstream_impact: string[];
  conflict_id: string | null;
  change_reason?: string | null;
}

export interface ScopeDiffProposal {
  diff_id: string;
  base_version: number;
  proposed_version: number;
  created_at: string;
  source_input_id: string;
  workflow_stage: string;
  lines: ScopeDiffLine[];
  summary: Record<string, number>;
  proposed_requirements: RequirementNode[];
  clarification_note: string | null;
}

export interface BQSComponent {
  name: string;
  weight: number;
  raw_score: number;
  weighted_points: number;
  detail: string;
}

export interface BQSBreakdown {
  total_score: number;
  components: BQSComponent[];
  guardrail_note: string;
}

export interface AssumptionMeter {
  unconfirmed_percentage: number;
  confirmed_percentage: number;
  unresolved_count: number;
  total_count: number;
  high_blocking_unresolved: string[];
}

export interface ActivityEntry {
  activity_id: string;
  timestamp: string;
  module: string;
  summary: string;
  actor: string;
}

export interface VersionSnapshot {
  snapshot_id?: string;
  project_id?: string | null;
  version: number;
  timestamp: string;
  trigger_action: string;
  summary: string;
  requirements: RequirementNode[];
  interpretations: InterpretationRecord[];
  decisions: DecisionRecord[];
  conflicts: ConflictCard[];
  bqs_score: number;
  assumption_unconfirmed_pct: number;
  activity_log?: ActivityEntry[];
  brief_overrides?: Record<string, string>;
}

export interface ValidationIssue {
  severity: 'error' | 'warning' | 'info';
  code: string;
  requirement_id: string | null;
  message: string;
}

export interface SharedProjectContext {
  project_id: string;
  name: string;
  client_name: string;
  version: number;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
  raw_inputs: RawClientInput[];
  requirements: RequirementNode[];
  interpretations: InterpretationRecord[];
  decisions: DecisionRecord[];
  comparisons: DecisionComparison[];
  conflicts: ConflictCard[];
  pending_diff: ScopeDiffProposal | null;
  snapshots: VersionSnapshot[];
  activity_log: ActivityEntry[];
  brief_overrides: Record<string, string>;
}

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  llm_provider?: string;
  llm_configured?: boolean;
  llm_model?: string;
  groq_configured?: boolean;
  groq_model?: string;
  gemini_configured: boolean;
  gemini_model: string;
}

export interface AnalyzeResponse {
  project_context: SharedProjectContext;
  extracted_count: number;
  unverified_quote_count: number;
  warnings: string[];
  bqs: BQSBreakdown;
  assumption_meter: AssumptionMeter;
}

export interface ValidateResponse {
  valid: boolean;
  project_context: SharedProjectContext;
  issues: ValidationIssue[];
  bqs: BQSBreakdown;
  assumption_meter: AssumptionMeter;
}

export interface ReadingsResponse {
  project_context: SharedProjectContext;
  interpretation: InterpretationRecord;
  decision_evaluation: DecisionComparison;
  bqs: BQSBreakdown;
  assumption_meter: AssumptionMeter;
}

export interface ReconcileResponse {
  project_context: SharedProjectContext;
  conflicts_created: ConflictCard[];
  proposed_changes_count: number;
  reply_quote_warnings: string[];
}

export interface DiffResponse {
  project_context: SharedProjectContext;
  scope_diff: ScopeDiffProposal;
  snapshot_created: VersionSnapshot | null;
  bqs: BQSBreakdown;
  assumption_meter: AssumptionMeter;
}

export interface DeliverableItem {
  requirement_id: string;
  title: string;
  category: RequirementCategory;
  source_quote: string;
  version: number;
}

export interface ApprovedProjectBrief {
  project_id: string;
  project_name: string;
  client_name: string;
  version: number;
  generated_at: string;
  is_demo: boolean;
  overview: string;
  confirmed_requirements: RequirementNode[];
  functional_requirements: RequirementNode[];
  non_functional_requirements: RequirementNode[];
  user_roles: RequirementNode[];
  technical_constraints: RequirementNode[];
  deadlines_and_deliverables: RequirementNode[];
  approved_interpretations: InterpretationRecord[];
  decisions_and_rationale: DecisionRecord[];
  interpretation_context_warnings?: Array<{
    requirement_id: string;
    interpretation_id: string;
    source_context_version?: number | null;
    decision_context_version?: number | null;
    current_version: number;
    message: string;
    earlier_deadline_mentions?: string[];
    current_deadlines?: Array<{
      requirement_id: string;
      title: string;
      description: string;
      category?: string;
    }>;
  }>;
  dependencies: Array<{ requirement_id: string; title: string; depends_on: string[] }>;
  deliverables_checklist: DeliverableItem[];
  unresolved_questions: Array<Record<string, unknown>>;
  markdown_document: string;
}

export interface BriefResponse {
  brief: ApprovedProjectBrief;
  bqs: BQSBreakdown;
  assumption_meter: AssumptionMeter;
  replay_version: number;
  project_context: SharedProjectContext;
}
