from __future__ import annotations

from app.core.exceptions import BriefReadyError
from app.models.schemas import (
    ApprovedProjectBrief,
    BriefRequest,
    BriefResponse,
    DeliverableItem,
    SharedProjectContext,
    utc_now_iso,
)
from app.services.metrics import compute_assumption_meter, compute_bqs


def generate_approved_brief(req: BriefRequest) -> BriefResponse:
    """Generate editable Project Brief strictly from approved state (supports Decision Replay)."""
    ctx = req.project_context
    if req.brief_overrides is not None:
        ctx = ctx.model_copy(update={"brief_overrides": req.brief_overrides})

    replay_version = ctx.version
    if req.snapshot_version is not None:
        snap = next((s for s in ctx.snapshots if s.version == req.snapshot_version), None)
        if snap is None:
            raise BriefReadyError(
                code="SNAPSHOT_NOT_FOUND",
                message=f"Version snapshot v{req.snapshot_version} was not found.",
                status_code=404,
            )
        replay_version = snap.version
        view_ctx = ctx.model_copy(
            update={
                "version": snap.version,
                "requirements": snap.requirements,
                "interpretations": snap.interpretations,
                "decisions": snap.decisions,
                "conflicts": snap.conflicts,
            }
        )
    else:
        view_ctx = ctx

    # STRICT GUARDRAIL: Only human-approved items enter confirmed brief sections.
    # Requirements held by an Open Conflict Card (or still classified as Conflict) are
    # never confirmed scope, even if a previous version was human-approved.
    open_conflict_ids: set[str] = set()
    for conflict in view_ctx.conflicts:
        if conflict.status == "Open":
            open_conflict_ids.update(conflict.affected_requirement_ids)

    approved = [
        r
        for r in view_ctx.requirements
        if r.approval_status == "Approved"
        and r.state != "Conflict"
        and r.requirement_id not in open_conflict_ids
    ]
    approved_ids = {r.requirement_id for r in approved}
    unapproved = [
        r for r in view_ctx.requirements if r.requirement_id not in approved_ids
    ]

    functional = [r for r in approved if r.category == "functional"]
    non_functional = [r for r in approved if r.category == "non_functional"]
    roles = [r for r in approved if r.category == "role"]
    constraints = [r for r in approved if r.category == "constraint"]
    deadlines_delivs = [r for r in approved if r.category in ("deadline", "deliverable")]

    approved_interps = [
        i
        for i in view_ctx.interpretations
        if i.requirement_id in approved_ids
        and i.review_status in ("SelectedA", "SelectedB", "SelectedBoth", "Custom")
    ]

    dependencies = [
        {"requirement_id": r.requirement_id, "title": r.title, "depends_on": r.depends_on}
        for r in approved
        if r.depends_on
    ]

    checklist = [
        DeliverableItem(
            requirement_id=r.requirement_id,
            title=r.title,
            category=r.category,
            source_quote=r.source_quote,
            version=r.version,
        )
        for r in approved
    ]

    unresolved_questions: list[dict[str, object]] = [
        {
            "requirement_id": r.requirement_id,
            "title": r.title,
            "state": r.state,
            "approval_status": r.approval_status,
            "reason": r.verification_note or f"Requirement is {r.state} / {r.approval_status}",
        }
        for r in unapproved
    ]
    for c in view_ctx.conflicts:
        if c.status == "Open":
            unresolved_questions.append(
                {
                    "conflict_id": c.conflict_id,
                    "affected_requirement_ids": c.affected_requirement_ids,
                    "state": "Conflict",
                    "reason": c.conflict_explanation,
                }
            )

    bqs = compute_bqs(view_ctx)
    meter = compute_assumption_meter(view_ctx)

    default_overview = (
        f"Approved Project Brief for {view_ctx.name} (Client: {view_ctx.client_name}, v{replay_version}). "
        f"{len(approved)} of {len(view_ctx.requirements)} requirements are human-approved; "
        f"{len(unresolved_questions)} unresolved question(s) remain outside confirmed scope."
    )
    overview = view_ctx.brief_overrides.get("overview", default_overview)

    md_lines = [
        f"# {view_ctx.name} — Approved Project Brief (v{replay_version})",
        f"**Client:** {view_ctx.client_name} | **BQS (Completeness):** {bqs.total_score}/100 | **Assumption Meter:** {meter.unconfirmed_percentage}% To Be Confirmed",
        "",
        "## Overview",
        overview,
        "",
        f"## Confirmed & Approved Requirements ({len(approved)})",
    ]
    if approved:
        for r in approved:
            md_lines.append(
                f"- **{r.requirement_id} [{r.category}] {r.title}**: {r.description} *(Quote: \"{r.source_quote}\" | Verified: {r.quote_verified})*"
            )
    else:
        md_lines.append("- *No requirements have been human-approved yet.*")

    md_lines.extend(["", f"## Decisions & Rationale ({len(view_ctx.decisions)})"])
    for d in view_ctx.decisions:
        md_lines.append(
            f"- **{d.decision_id} ({d.requirement_id})**: Selected `{d.selected_option}` — {d.rationale} *(Owner: {d.owner})*"
        )

    md_lines.extend(["", f"## Unresolved Questions & Pending Scope ({len(unresolved_questions)})"])
    for uq in unresolved_questions:
        md_lines.append(f"- **{uq.get('requirement_id') or uq.get('conflict_id')}** [{uq.get('state')}]: {uq.get('reason')}")

    md_lines.extend(["", f"> {bqs.guardrail_note}"])

    brief = ApprovedProjectBrief(
        project_id=view_ctx.project_id,
        project_name=view_ctx.name,
        client_name=view_ctx.client_name,
        version=replay_version,
        generated_at=utc_now_iso(),
        is_demo=view_ctx.is_demo,
        overview=overview,
        confirmed_requirements=approved,
        functional_requirements=functional,
        non_functional_requirements=non_functional,
        user_roles=roles,
        technical_constraints=constraints,
        deadlines_and_deliverables=deadlines_delivs,
        approved_interpretations=approved_interps,
        decisions_and_rationale=view_ctx.decisions,
        dependencies=dependencies,
        deliverables_checklist=checklist,
        unresolved_questions=unresolved_questions,
        markdown_document="\n".join(md_lines),
    )

    return BriefResponse(
        brief=brief,
        bqs=bqs,
        assumption_meter=meter,
        replay_version=replay_version,
        project_context=ctx,
    )
