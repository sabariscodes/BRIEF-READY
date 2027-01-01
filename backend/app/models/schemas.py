from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


RequirementState = Literal["Confirmed", "Unclear", "Missing", "Conflict"]
ApprovalStatus = Literal["Pending", "Approved", "Rejected", "NeedsClarification"]
RequirementCategory = Literal[
    "functional",
    "non_functional",
    "role",
    "constraint",
    "deadline",
    "deliverable",
]
ReviewStatus = Literal[
    "Pending",
    "SelectedA",
    "SelectedB",
    "SelectedBoth",
    "Custom",
    "Unsure",
]
DiffKind = Literal["added", "modified", "removed", "unchanged", "conflicting"]
GateAction = Literal["ApproveMerge", "KeepPrevious", "RequestClarification"]
ConflictResolutionAction = Literal[
    "AdoptNew",
    "KeepApproved",
    "MergeCustom",
    "RequestClarification",
]
WorkflowStage = Literal[
    "Proposed",
    "Validated",
    "ImpactCalculated",
    "DiffGenerated",
    "InReview",
    "ConflictsResolved",
    "Approved",
    "Merged",
    "KeptPrevious",
    "ClarificationRequested",
]


class RawClientInput(BaseModel):
    input_id: str
    kind: Literal["intake", "reply"] = "intake"
    text: str
    created_at: str = Field(default_factory=utc_now_iso)


class RequirementRevision(BaseModel):
    version: int
    title: str
    description: str
    state: RequirementState
    approval_status: ApprovalStatus
    source_quote: str
    quote_verified: bool
    changed_at: str = Field(default_factory=utc_now_iso)
    change_reason: str = "Initial extraction"


class RequirementNode(BaseModel):
    requirement_id: str
    title: str
    description: str
    category: RequirementCategory = "functional"
    source_quote: str = ""
    additional_evidence: list[str] = Field(default_factory=list)
    source_input_id: str = "IN-01"
    state: RequirementState = "Unclear"
    approval_status: ApprovalStatus = "Pending"
    depends_on: list[str] = Field(default_factory=list)
    implied_screens: int = Field(default=1, ge=0, le=50)
    implied_tables: int = Field(default=0, ge=0, le=50)
    version: int = Field(default=1, ge=1)
    history: list[RequirementRevision] = Field(default_factory=list)
    quote_verified: bool = False
    review_flagged: bool = False
    verification_note: str | None = None
    ambiguous_terms: list[str] = Field(default_factory=list)


class ReadingOption(BaseModel):
    label: Literal["A", "B"]
    interpretation_title: str
    summary: str = ""
    implied_functionality: list[str] = Field(default_factory=list)
    scope_inclusions: list[str] = Field(default_factory=list)
    scope_exclusions: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    # Deterministically calculated from requirement graph + component rules
    added_screens_delta: int = Field(default=0, ge=0)
    added_tables_delta: int = Field(default=0, ge=0)
    dependency_edges_delta: int = Field(default=0, ge=0)


class ScopeStrip(BaseModel):
    reading_a_screens: int
    reading_a_tables: int
    reading_a_dependencies: int
    reading_b_screens: int
    reading_b_tables: int
    reading_b_dependencies: int
    downstream_affected_ids: list[str] = Field(default_factory=list)
    blocking_impact_b: float = Field(ge=0.0, le=1.0)
    scope_divergence_d: float = Field(ge=0.0, le=1.0)
    priority_score_p: float = Field(ge=0.0, le=1.0)


class InterpretationRecord(BaseModel):
    interpretation_id: str
    requirement_id: str
    source_statement: str
    reading_a: ReadingOption
    reading_b: ReadingOption
    scope_strip: ScopeStrip
    review_status: ReviewStatus = "Pending"
    custom_explanation: str | None = None
    selected_at: str | None = None
    source_context_version: int | None = None
    source_requirement_versions: dict[str, int] = Field(default_factory=dict)
    decision_context_version: int | None = None


class DecisionWeights(BaseModel):
    requirement_alignment: float = Field(default=0.25, ge=0.0, le=10.0)
    technical_feasibility: float = Field(default=0.20, ge=0.0, le=10.0)
    user_experience: float = Field(default=0.20, ge=0.0, le=10.0)
    dependency_impact: float = Field(default=0.20, ge=0.0, le=10.0)
    scalability: float = Field(default=0.15, ge=0.0, le=10.0)

    def normalized(self) -> dict[str, float]:
        raw = {
            "requirement_alignment": self.requirement_alignment,
            "technical_feasibility": self.technical_feasibility,
            "user_experience": self.user_experience,
            "dependency_impact": self.dependency_impact,
            "scalability": self.scalability,
        }
        total = sum(raw.values())
        if total <= 0:
            return {
                "requirement_alignment": 0.25,
                "technical_feasibility": 0.20,
                "user_experience": 0.20,
                "dependency_impact": 0.20,
                "scalability": 0.15,
            }
        return {k: round(v / total, 4) for k, v in raw.items()}


class AlternativeComparison(BaseModel):
    option_key: str
    option_label: str
    scores: dict[str, float]
    weighted_score: float = Field(ge=0.0, le=10.0)
    trade_off_explanation: str
    risks: list[str] = Field(default_factory=list)
    benefits: list[str] = Field(default_factory=list)


class DecisionComparison(BaseModel):
    requirement_id: str
    interpretation_id: str | None = None
    priority_score: float = Field(ge=0.0, le=1.0)
    blocking_impact_b: float = Field(ge=0.0, le=1.0)
    scope_divergence_d: float = Field(ge=0.0, le=1.0)
    weights_used: dict[str, float]
    alternatives: list[AlternativeComparison]
    advisory_recommendation: str
    advisory_rationale: str


class DecisionRecord(BaseModel):
    decision_id: str
    requirement_id: str
    interpretation_id: str | None = None
    alternatives: list[str]
    evaluation_results: list[AlternativeComparison] = Field(default_factory=list)
    selected_option: str
    rationale: str
    owner: str
    timestamp: str = Field(default_factory=utc_now_iso)
    priority_score: float = Field(default=0.0, ge=0.0, le=1.0)
    conflict_id: str | None = None
    resolution_choice: ConflictResolutionAction | None = None
    downstream_impact: list[str] = Field(default_factory=list)
    context_version: int | None = None


class ConflictCard(BaseModel):
    conflict_id: str
    affected_requirement_ids: list[str]
    original_approved_statement: str
    new_client_statement: str
    new_input_id: str
    new_quote_verified: bool = False
    conflict_explanation: str
    downstream_impact: list[str] = Field(default_factory=list)
    current_version: int = 1
    previous_state: RequirementState | None = None
    proposed_resolution: str
    status: Literal["Open", "Resolved"] = "Open"
    resolution_choice: ConflictResolutionAction | None = None
    custom_merged_text: str | None = None
    resolved_by: str | None = None
    resolved_at: str | None = None


class ScopeDiffLine(BaseModel):
    requirement_id: str
    title: str
    change_type: DiffKind
    previous_text: str | None = None
    proposed_text: str | None = None
    previous_state: RequirementState | None = None
    proposed_state: RequirementState | None = None
    source_quote: str = ""
    quote_verified: bool = False
    downstream_impact: list[str] = Field(default_factory=list)
    conflict_id: str | None = None
    change_reason: str | None = None


class ScopeDiffProposal(BaseModel):
    diff_id: str
    base_version: int
    proposed_version: int
    created_at: str = Field(default_factory=utc_now_iso)
    source_input_id: str = ""
    workflow_stage: WorkflowStage = "DiffGenerated"
    lines: list[ScopeDiffLine] = Field(default_factory=list)
    summary: dict[str, int] = Field(default_factory=dict)
    proposed_requirements: list[RequirementNode] = Field(default_factory=list)
    clarification_note: str | None = None


class BQSComponent(BaseModel):
    name: str
    weight: float
    raw_score: float = Field(ge=0.0, le=100.0)
    weighted_points: float = Field(ge=0.0, le=100.0)
    detail: str


class BQSBreakdown(BaseModel):
    total_score: float = Field(ge=0.0, le=100.0)
    components: list[BQSComponent]
    guardrail_note: str = (
        "High BQS measures brief completeness and evidence traceability—NOT client approval or guaranteed project success."
    )


class AssumptionMeter(BaseModel):
    unconfirmed_percentage: float = Field(ge=0.0, le=100.0)
    confirmed_percentage: float = Field(ge=0.0, le=100.0)
    unresolved_count: int = Field(ge=0)
    total_count: int = Field(ge=0)
    high_blocking_unresolved: list[str] = Field(default_factory=list)


class ActivityEntry(BaseModel):
    activity_id: str
    timestamp: str = Field(default_factory=utc_now_iso)
    module: str
    summary: str
    actor: str = "System"


class VersionSnapshot(BaseModel):
    snapshot_id: str = ""
    project_id: str | None = None
    version: int
    timestamp: str = Field(default_factory=utc_now_iso)
    trigger_action: str
    summary: str
    requirements: list[RequirementNode]
    interpretations: list[InterpretationRecord]
    decisions: list[DecisionRecord]
    conflicts: list[ConflictCard]
    bqs_score: float
    assumption_unconfirmed_pct: float
    activity_log: list[ActivityEntry] = Field(default_factory=list)
    brief_overrides: dict[str, str] = Field(default_factory=dict)


class ValidationIssue(BaseModel):
    severity: Literal["error", "warning", "info"]
    code: str
    requirement_id: str | None = None
    message: str


class SharedProjectContext(BaseModel):
    project_id: str
    name: str
    client_name: str = "Client"
    version: int = Field(default=1, ge=1)
    is_demo: bool = False
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)
    raw_inputs: list[RawClientInput] = Field(default_factory=list)
    requirements: list[RequirementNode] = Field(default_factory=list)
    interpretations: list[InterpretationRecord] = Field(default_factory=list)
    decisions: list[DecisionRecord] = Field(default_factory=list)
    comparisons: list[DecisionComparison] = Field(default_factory=list)
    conflicts: list[ConflictCard] = Field(default_factory=list)
    pending_diff: ScopeDiffProposal | None = None
    snapshots: list[VersionSnapshot] = Field(default_factory=list)
    activity_log: list[ActivityEntry] = Field(default_factory=list)
    brief_overrides: dict[str, str] = Field(default_factory=dict)


# ---------- API Request / Response Schemas ----------

class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "briefready-backend"
    version: str
    llm_provider: str = "gemini"
    llm_configured: bool = False
    llm_model: str = ""
    groq_configured: bool = False
    groq_model: str = "openai/gpt-oss-120b"
    gemini_configured: bool
    gemini_model: str


class AnalyzeRequest(BaseModel):
    project_id: str = Field(min_length=1, max_length=100)
    project_name: str = Field(min_length=1, max_length=200)
    client_name: str = Field(default="Client", max_length=120)
    raw_text: str = Field(min_length=1)
    existing_context: SharedProjectContext | None = None

    @field_validator("raw_text")
    @classmethod
    def check_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Client request text cannot be empty or whitespace only.")
        return v


class AnalyzeResponse(BaseModel):
    project_context: SharedProjectContext
    extracted_count: int
    unverified_quote_count: int
    warnings: list[str] = Field(default_factory=list)
    bqs: BQSBreakdown
    assumption_meter: AssumptionMeter


class ValidateRequest(BaseModel):
    project_context: SharedProjectContext


class ValidateResponse(BaseModel):
    valid: bool
    project_context: SharedProjectContext
    issues: list[ValidationIssue] = Field(default_factory=list)
    bqs: BQSBreakdown
    assumption_meter: AssumptionMeter


class HumanReadingDecision(BaseModel):
    selected_option: ReviewStatus
    rationale: str = Field(min_length=1)
    owner: str = Field(default="Developer", min_length=1)
    custom_explanation: str | None = None


class ReadingsRequest(BaseModel):
    project_context: SharedProjectContext
    requirement_id: str = Field(min_length=1)
    action: Literal["generate", "evaluate", "decide"] = "generate"
    weights: DecisionWeights = Field(default_factory=DecisionWeights)
    human_decision: HumanReadingDecision | None = None


class ReadingsResponse(BaseModel):
    project_context: SharedProjectContext
    interpretation: InterpretationRecord
    decision_evaluation: DecisionComparison
    bqs: BQSBreakdown
    assumption_meter: AssumptionMeter


class ReconcileRequest(BaseModel):
    project_context: SharedProjectContext
    reply_text: str = Field(min_length=1)

    @field_validator("reply_text")
    @classmethod
    def check_reply_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Client reply text cannot be empty.")
        return v


class ReconcileResponse(BaseModel):
    project_context: SharedProjectContext
    conflicts_created: list[ConflictCard] = Field(default_factory=list)
    proposed_changes_count: int
    reply_quote_warnings: list[str] = Field(default_factory=list)


class ConflictResolutionInput(BaseModel):
    conflict_id: str
    resolution: ConflictResolutionAction
    custom_merged_text: str | None = None
    rationale: str = Field(default="Resolved via Scope Diff review")
    owner: str = Field(default="Developer")


class GateDecisionInput(BaseModel):
    action: GateAction
    conflict_resolutions: list[ConflictResolutionInput] = Field(default_factory=list)
    approved_req_ids: list[str] = Field(default_factory=list)
    rejected_req_ids: list[str] = Field(default_factory=list)
    reviewer: str = Field(default="Developer", min_length=1)
    note: str = ""


class DiffRequest(BaseModel):
    project_context: SharedProjectContext
    action: Literal["compute", "apply_gate"] = "compute"
    gate_decision: GateDecisionInput | None = None


class DiffResponse(BaseModel):
    project_context: SharedProjectContext
    scope_diff: ScopeDiffProposal
    snapshot_created: VersionSnapshot | None = None
    bqs: BQSBreakdown
    assumption_meter: AssumptionMeter


class BriefRequest(BaseModel):
    project_context: SharedProjectContext
    snapshot_version: int | None = None
    brief_overrides: dict[str, str] | None = None


class DeliverableItem(BaseModel):
    requirement_id: str
    title: str
    category: RequirementCategory
    source_quote: str
    version: int


class ApprovedProjectBrief(BaseModel):
    project_id: str
    project_name: str
    client_name: str
    version: int
    generated_at: str
    is_demo: bool = False
    overview: str
    confirmed_requirements: list[RequirementNode]
    functional_requirements: list[RequirementNode]
    non_functional_requirements: list[RequirementNode]
    user_roles: list[RequirementNode]
    technical_constraints: list[RequirementNode]
    deadlines_and_deliverables: list[RequirementNode]
    approved_interpretations: list[InterpretationRecord]
    decisions_and_rationale: list[DecisionRecord]
    interpretation_context_warnings: list[dict[str, Any]] = Field(default_factory=list)
    dependencies: list[dict[str, Any]]
    deliverables_checklist: list[DeliverableItem]
    unresolved_questions: list[dict[str, Any]]
    markdown_document: str


class BriefResponse(BaseModel):
    brief: ApprovedProjectBrief
    bqs: BQSBreakdown
    assumption_meter: AssumptionMeter
    replay_version: int
    project_context: SharedProjectContext
