from __future__ import annotations

from app.models.schemas import (
    SharedProjectContext,
    ValidateResponse,
    ValidationIssue,
)
from app.services.evidence import verify_all_quotes
from app.services.graph_engine import validate_dependency_graph
from app.services.metrics import compute_assumption_meter, compute_bqs


def validate_project_context(context: SharedProjectContext) -> ValidateResponse:
    """Run full deterministic evidence, state-transition, and dependency-graph validation."""
    verified_reqs, quote_issues = verify_all_quotes(context)
    graph_issues = validate_dependency_graph(verified_reqs)
    state_issues: list[ValidationIssue] = []

    for r in verified_reqs:
        if r.approval_status == "Approved" and r.state == "Missing":
            state_issues.append(
                ValidationIssue(
                    severity="error",
                    code="INVALID_APPROVAL_STATE",
                    requirement_id=r.requirement_id,
                    message=f"{r.requirement_id} cannot be Approved while state is Missing.",
                )
            )
        if r.approval_status == "Approved" and not r.quote_verified:
            state_issues.append(
                ValidationIssue(
                    severity="warning",
                    code="APPROVED_WITHOUT_VERIFIED_QUOTE",
                    requirement_id=r.requirement_id,
                    message=f"{r.requirement_id} is Approved but lacks a verbatim verified source quote.",
                )
            )

    req_ids = {r.requirement_id for r in verified_reqs}
    for interp in context.interpretations:
        if interp.requirement_id not in req_ids:
            state_issues.append(
                ValidationIssue(
                    severity="error",
                    code="ORPHAN_INTERPRETATION",
                    requirement_id=interp.requirement_id,
                    message=f"{interp.interpretation_id} references unknown requirement {interp.requirement_id}.",
                )
            )

    all_issues = [*quote_issues, *graph_issues, *state_issues]
    updated_ctx = context.model_copy(update={"requirements": verified_reqs})
    has_errors = any(i.severity == "error" for i in all_issues)

    return ValidateResponse(
        valid=not has_errors,
        project_context=updated_ctx,
        issues=all_issues,
        bqs=compute_bqs(updated_ctx),
        assumption_meter=compute_assumption_meter(updated_ctx),
    )
