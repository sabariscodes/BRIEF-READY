from __future__ import annotations

import re
from datetime import datetime
from app.core.exceptions import BriefReadyError
from app.models.schemas import (
    ApprovedProjectBrief,
    BriefRequest,
    BriefResponse,
    DeliverableItem,
    InterpretationRecord,
    SharedProjectContext,
    utc_now_iso,
)
from app.services.metrics import (
    compute_assumption_meter,
    compute_bqs,
    select_snapshot_for_version,
)

_APPROVED_REVIEW_STATUSES = ("SelectedA", "SelectedB", "SelectedBoth", "Custom")
_DURATION_PATTERN = re.compile(
    r"\b(\d+)\s*[-– ]?\s*(days?|weeks?|months?)\b",
    re.IGNORECASE,
)


def _duration_tokens(text: str | None) -> set[tuple[int, str]]:
    if not text:
        return set()
    tokens: set[tuple[int, str]] = set()
    for match in _DURATION_PATTERN.finditer(text):
        unit = match.group(2).lower().rstrip("s")
        tokens.add((int(match.group(1)), unit))
    return tokens


def _duration_mentions(text: str | None) -> list[str]:
    if not text:
        return []
    mentions: list[str] = []
    for match in _DURATION_PATTERN.finditer(text):
        phrase = " ".join(match.group(0).split())
        if phrase.lower() not in {m.lower() for m in mentions}:
            mentions.append(phrase)
    return mentions


def _interpretation_wording(interpretation: InterpretationRecord) -> str:
    readings = []
    if interpretation.review_status in ("SelectedA", "SelectedBoth", "Custom"):
        readings.append(interpretation.reading_a)
    if interpretation.review_status in ("SelectedB", "SelectedBoth", "Custom"):
        readings.append(interpretation.reading_b)
    if not readings:
        readings = [interpretation.reading_a, interpretation.reading_b]
    parts: list[str] = []
    for reading in readings:
        parts.extend(
            [
                reading.interpretation_title,
                reading.summary,
                *reading.implied_functionality,
                *reading.scope_inclusions,
                *reading.scope_exclusions,
                *reading.assumptions,
            ]
        )
    return " ".join(part for part in parts if part)


def _has_deadline_duration_mismatch(
    interpretation: InterpretationRecord,
    context: SharedProjectContext,
) -> bool:
    current_deadlines = [
        requirement
        for requirement in context.requirements
        if requirement.category in ("deadline", "deliverable")
        and requirement.approval_status == "Approved"
        and requirement.state != "Conflict"
    ]
    current_tokens = _duration_tokens(
        " ".join(requirement.description for requirement in current_deadlines)
    )
    interp_tokens = _duration_tokens(_interpretation_wording(interpretation))
    return bool(
        current_tokens
        and interp_tokens
        and interp_tokens.isdisjoint(current_tokens)
    )


def _fallback_legacy_context_is_stale(
    interpretation: InterpretationRecord,
    context: SharedProjectContext,
) -> bool:
    """Detect drift for legacy interpretations that lack source metadata."""
    current_deadlines = [
        requirement
        for requirement in context.requirements
        if requirement.category in ("deadline", "deliverable")
        and requirement.approval_status == "Approved"
        and requirement.state != "Conflict"
    ]
    current_deadline_text = " ".join(r.description for r in current_deadlines)
    current_tokens = _duration_tokens(current_deadline_text)
    wording = _interpretation_wording(interpretation)
    interp_tokens = _duration_tokens(wording)

    if current_tokens and interp_tokens:
        if interp_tokens.isdisjoint(current_tokens):
            return True

    for requirement in current_deadlines:
        deadline_changed = requirement.version > 1 or len(requirement.history) > 1
        if deadline_changed and current_tokens and not (interp_tokens & current_tokens):
            return True
        if deadline_changed and not interp_tokens:
            return True

    latest_decision = next(
        (
            decision
            for decision in reversed(context.decisions)
            if decision.requirement_id == interpretation.requirement_id
            and decision.selected_option.startswith("Reading")
        ),
        None,
    )
    reference_ms = _parse_timestamp(
        interpretation.selected_at
        or (latest_decision.timestamp if latest_decision else None)
    )
    if reference_ms is not None:
        for requirement in context.requirements:
            for revision in requirement.history:
                changed_ms = _parse_timestamp(revision.changed_at)
                if changed_ms is not None and changed_ms > reference_ms:
                    return True
    return False


def _parse_timestamp(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _is_interpretation_context_stale(
    interpretation: InterpretationRecord,
    context: SharedProjectContext,
) -> bool:
    if interpretation.review_status not in _APPROVED_REVIEW_STATUSES:
        return False
    if _has_deadline_duration_mismatch(interpretation, context):
        return True
    if (
        interpretation.decision_context_version is not None
        and interpretation.decision_context_version != context.version
    ):
        return True
    source_versions = interpretation.source_requirement_versions or {}
    if source_versions:
        target_id = interpretation.requirement_id
        current_by_id = {r.requirement_id: r for r in context.requirements}
        source_other_ids = sorted(
            rid for rid in source_versions if rid != target_id
        )
        current_other_ids = sorted(
            rid for rid in current_by_id if rid != target_id
        )
        if source_other_ids != current_other_ids:
            return True
        for rid in source_other_ids:
            if current_by_id[rid].version != source_versions[rid]:
                return True
        return False
    return _fallback_legacy_context_is_stale(interpretation, context)


def generate_approved_brief(req: BriefRequest) -> BriefResponse:
    """Generate editable Project Brief strictly from approved state (supports Decision Replay)."""
    ctx = req.project_context
    replay_version = ctx.version
    if req.snapshot_version is not None:
        snap = select_snapshot_for_version(ctx, req.snapshot_version)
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
                "activity_log": snap.activity_log,
                "brief_overrides": dict(snap.brief_overrides),
            }
        )
    else:
        if req.brief_overrides is not None:
            ctx = ctx.model_copy(update={"brief_overrides": req.brief_overrides})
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

    current_deadline_context = [
        {
            "requirement_id": r.requirement_id,
            "title": r.title,
            "description": r.description,
            "category": r.category,
        }
        for r in deadlines_delivs
    ]
    interpretation_context_warnings: list[dict[str, object]] = []
    for interp in approved_interps:
        if not _is_interpretation_context_stale(interp, view_ctx):
            continue
        earlier_mentions = _duration_mentions(_interpretation_wording(interp))
        deadline_text = "; ".join(
            f"{d['requirement_id']} — {d['description']}"
            for d in current_deadline_context
        )
        earlier_note = (
            " Earlier decision context (preserved): original approved interpretation "
            f"references {', '.join(earlier_mentions)} timing."
            if earlier_mentions
            else ""
        )
        deadline_note = (
            f" Current approved deadline context: {deadline_text}."
            if deadline_text
            else ""
        )
        interpretation_context_warnings.append(
            {
                "requirement_id": interp.requirement_id,
                "interpretation_id": interp.interpretation_id,
                "source_context_version": interp.source_context_version,
                "decision_context_version": interp.decision_context_version,
                "current_version": view_ctx.version,
                "message": (
                    f"Approved interpretation for {interp.requirement_id} was approved under an "
                    f"earlier project context.{earlier_note}{deadline_note} The original wording "
                    "and source quote are preserved and were not rewritten or reconfirmed by "
                    "the client."
                ),
                "earlier_deadline_mentions": earlier_mentions,
                "current_deadlines": current_deadline_context,
            }
        )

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

    def _append_category(heading: str, items: list) -> None:
        if not items:
            return
        md_lines.extend(["", f"### {heading} ({len(items)})"])
        for r in items:
            md_lines.append(f"- **{r.requirement_id} {r.title}**: {r.description}")

    _append_category("Functional Requirements", functional)
    _append_category("Non-Functional Requirements", non_functional)
    _append_category("User Roles", roles)
    _append_category("Technical Constraints", constraints)
    _append_category("Deadlines & Deliverables", deadlines_delivs)

    if dependencies:
        md_lines.extend(["", f"## Dependencies ({len(dependencies)})"])
        for dep in dependencies:
            md_lines.append(
                f"- **{dep['requirement_id']} {dep['title']}** → depends on `{', '.join(dep['depends_on'])}`"
            )

    md_lines.extend(["", f"## Deliverables Checklist ({len(checklist)})"])
    if checklist:
        for item in checklist:
            md_lines.append(f"- [ ] **{item.requirement_id}** — {item.title} *(v{item.version})*")
    else:
        md_lines.append("- *No approved deliverables yet.*")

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
        interpretation_context_warnings=interpretation_context_warnings,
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
