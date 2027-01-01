from __future__ import annotations

import re

from app.core.exceptions import BriefReadyError, ValidationConflictError
from app.models.schemas import (
    ActivityEntry,
    ConflictCard,
    ConflictResolutionInput,
    DecisionRecord,
    DiffRequest,
    DiffResponse,
    RequirementNode,
    RequirementRevision,
    RequirementState,
    ScopeDiffLine,
    ScopeDiffProposal,
    SharedProjectContext,
    VersionSnapshot,
    utc_now_iso,
)
from app.services.graph_engine import get_downstream_dependents
from app.services.metrics import (
    build_snapshot,
    compute_assumption_meter,
    compute_bqs,
    select_snapshot_for_version,
)
from app.services.requirement_integrity import append_verified_quote


def _normalize_scope_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().casefold())


def _meaningful_change_fields(
    base: RequirementNode, current: RequirementNode
) -> list[str]:
    if base.state == "Missing" and not (
        current.quote_verified and current.source_quote.strip()
    ):
        return []
    fields: list[str] = []
    if _normalize_scope_text(base.title) != _normalize_scope_text(current.title):
        fields.append("title")
    if _normalize_scope_text(base.description) != _normalize_scope_text(current.description):
        fields.append("description")
    if base.category != current.category:
        fields.append("category")
    if base.state != current.state:
        fields.append("state")
    if base.approval_status != current.approval_status:
        fields.append("approval status")
    if _normalize_scope_text(base.source_quote) != _normalize_scope_text(current.source_quote):
        fields.append("source quote")
    if base.quote_verified != current.quote_verified:
        fields.append("quote verification")
    if base.depends_on != current.depends_on:
        fields.append("dependencies")
    return fields


def _select_base_requirements(context: SharedProjectContext) -> list[RequirementNode]:
    current_snapshot = select_snapshot_for_version(context, context.version)
    if current_snapshot is not None:
        return current_snapshot.requirements
    for snapshot in reversed(context.snapshots):
        if snapshot.version < context.version:
            return snapshot.requirements
    return context.requirements


def compute_diff_from_context(context: SharedProjectContext) -> ScopeDiffProposal:
    """Compute or refresh a ScopeDiffProposal comparing base snapshot vs current scope."""
    if context.pending_diff is not None and context.pending_diff.source_input_id.strip():
        return context.pending_diff

    base_requirements = _select_base_requirements(context)
    current_requirements = context.requirements
    base_by_id = {r.requirement_id: r for r in base_requirements}
    current_by_id = {r.requirement_id: r for r in current_requirements}

    open_conflict_map: dict[str, ConflictCard] = {}
    for c in context.conflicts:
        if c.status == "Open":
            for rid in c.affected_requirement_ids:
                open_conflict_map.setdefault(rid, c)

    ordered_ids: list[str] = []
    seen_ids: set[str] = set()
    for r in [*base_requirements, *current_requirements]:
        if r.requirement_id not in seen_ids:
            seen_ids.add(r.requirement_id)
            ordered_ids.append(r.requirement_id)

    lines: list[ScopeDiffLine] = []
    for rid in ordered_ids:
        base = base_by_id.get(rid)
        current = current_by_id.get(rid)
        c_card = open_conflict_map.get(rid)

        if current is not None and (current.state == "Conflict" or c_card is not None):
            proposed_text = (
                c_card.new_client_statement
                if c_card is not None
                else current.description
            )
            source_quote = (
                c_card.new_client_statement
                if c_card is not None
                else current.source_quote
            )
            quote_verified = (
                c_card.new_quote_verified
                if c_card is not None
                else current.quote_verified
            )
            reason = (
                f"Open conflict {c_card.conflict_id}: {c_card.conflict_explanation}"
                if c_card is not None
                else "Requirement is classified as Conflict and requires resolution."
            )
            lines.append(
                ScopeDiffLine(
                    requirement_id=rid,
                    title=current.title,
                    change_type="conflicting",
                    previous_text=base.description if base is not None else None,
                    proposed_text=proposed_text,
                    previous_state=base.state if base is not None else None,
                    proposed_state="Conflict",
                    source_quote=source_quote,
                    quote_verified=quote_verified,
                    downstream_impact=get_downstream_dependents(
                        rid, current_requirements
                    ),
                    conflict_id=c_card.conflict_id if c_card is not None else None,
                    change_reason=reason,
                )
            )
        elif base is None and current is not None:
            lines.append(
                ScopeDiffLine(
                    requirement_id=rid,
                    title=current.title,
                    change_type="added",
                    previous_text=None,
                    proposed_text=current.description,
                    previous_state=None,
                    proposed_state=current.state,
                    source_quote=current.source_quote,
                    quote_verified=current.quote_verified,
                    downstream_impact=[],
                    change_reason=f"New requirement not present in base v{context.version} snapshot.",
                )
            )
        elif current is None and base is not None:
            lines.append(
                ScopeDiffLine(
                    requirement_id=rid,
                    title=base.title,
                    change_type="removed",
                    previous_text=base.description,
                    proposed_text=None,
                    previous_state=base.state,
                    proposed_state=None,
                    source_quote=base.source_quote,
                    quote_verified=base.quote_verified,
                    downstream_impact=[],
                    change_reason=f"Requirement present in base v{context.version} snapshot but absent from current scope.",
                )
            )
        elif base is not None and current is not None:
            fields = _meaningful_change_fields(base, current)
            if fields:
                if base.state == "Missing" and current.quote_verified:
                    reason = (
                        "Verified new client evidence updates a previously Missing "
                        f"requirement; human approval required. Changed: {', '.join(fields)}."
                    )
                else:
                    reason = f"Changed: {', '.join(fields)}."
                lines.append(
                    ScopeDiffLine(
                        requirement_id=rid,
                        title=current.title,
                        change_type="modified",
                        previous_text=base.description,
                        proposed_text=current.description,
                        previous_state=base.state,
                        proposed_state=current.state,
                        source_quote=current.source_quote,
                        quote_verified=current.quote_verified,
                        downstream_impact=get_downstream_dependents(
                            rid, current_requirements
                        ),
                        change_reason=reason,
                    )
                )
            else:
                lines.append(
                    ScopeDiffLine(
                        requirement_id=rid,
                        title=base.title,
                        change_type="unchanged",
                        previous_text=base.description,
                        proposed_text=base.description,
                        previous_state=base.state,
                        proposed_state=base.state,
                        source_quote=base.source_quote,
                        quote_verified=base.quote_verified,
                        downstream_impact=[],
                        change_reason=None,
                    )
                )

    summary = {
        "added": sum(1 for l in lines if l.change_type == "added"),
        "modified": sum(1 for l in lines if l.change_type == "modified"),
        "removed": sum(1 for l in lines if l.change_type == "removed"),
        "conflicting": sum(1 for l in lines if l.change_type == "conflicting"),
        "unchanged": sum(1 for l in lines if l.change_type == "unchanged"),
    }
    return ScopeDiffProposal(
        diff_id=f"DIFF-{context.version + 1:02d}",
        base_version=context.version,
        proposed_version=context.version + 1,
        workflow_stage="DiffGenerated",
        lines=lines,
        summary=summary,
        proposed_requirements=[r.model_copy(deep=True) for r in context.requirements],
    )


_RESTORABLE_STATES: frozenset[str] = frozenset({"Confirmed", "Unclear", "Missing"})


def infer_previous_state(
    requirement: RequirementNode,
    context: SharedProjectContext,
    conflict: ConflictCard | None = None,
) -> RequirementState:
    """Determine the requirement state that existed before a Conflict lock was applied."""
    if (
        conflict is not None
        and conflict.previous_state is not None
        and conflict.previous_state in _RESTORABLE_STATES
    ):
        return conflict.previous_state
    for revision in reversed(requirement.history):
        if revision.state in _RESTORABLE_STATES:
            return revision.state
    for snapshot in reversed(context.snapshots):
        snap_req = next(
            (r for r in snapshot.requirements if r.requirement_id == requirement.requirement_id),
            None,
        )
        if snap_req is not None and snap_req.state in _RESTORABLE_STATES:
            return snap_req.state
    if requirement.approval_status == "Approved":
        return "Confirmed"
    return "Unclear"


def _validate_conflict_resolutions(
    conflicts: list[ConflictCard],
    resolutions: list[ConflictResolutionInput],
) -> dict[str, ConflictResolutionInput]:
    """Validate per-card resolution submissions and return a map keyed by conflict_id."""
    conflict_by_id = {c.conflict_id: c for c in conflicts}
    seen: set[str] = set()
    duplicate_ids: set[str] = set()
    for resolution in resolutions:
        if resolution.conflict_id in seen:
            duplicate_ids.add(resolution.conflict_id)
        seen.add(resolution.conflict_id)

    if duplicate_ids:
        dup_list = sorted(duplicate_ids)
        raise ValidationConflictError(
            message=f"Duplicate conflict resolution submissions: {', '.join(dup_list)}",
            code="DUPLICATE_CONFLICT_RESOLUTION",
            details={"duplicate_conflict_ids": dup_list},
        )

    for resolution in resolutions:
        card = conflict_by_id.get(resolution.conflict_id)
        if card is None:
            raise ValidationConflictError(
                message=f"Conflict '{resolution.conflict_id}' does not exist.",
                code="CONFLICT_NOT_FOUND",
                details={"conflict_id": resolution.conflict_id},
            )
        if card.status != "Open":
            raise ValidationConflictError(
                message=f"Conflict '{resolution.conflict_id}' is already resolved.",
                code="CONFLICT_ALREADY_RESOLVED",
                details={"conflict_id": resolution.conflict_id},
            )

    return {resolution.conflict_id: resolution for resolution in resolutions}


_DEFAULT_CONFLICT_RATIONALE = "Resolved via Scope Diff review"


def _complete_conflict_rationale(
    conflict_id: str,
    resolution_choice: str,
    rationale: str | None,
    fallback_note: str | None = None,
) -> str:
    """Ensure new conflict-resolution decisions store conflict ID and resolution choice."""
    default = f"Resolved {conflict_id} via {resolution_choice}"
    text = (rationale or "").strip()
    if text in ("", _DEFAULT_CONFLICT_RATIONALE):
        note = (fallback_note or "").strip()
        if note and conflict_id in note and resolution_choice in note:
            return note
        return default
    if conflict_id in text and resolution_choice in text:
        return text
    if conflict_id in text and text.lower().rstrip().endswith("via"):
        return f"{text.rstrip()} {resolution_choice}"
    if conflict_id not in text and resolution_choice not in text:
        return f"{text} (Conflict {conflict_id}, Resolution {resolution_choice})"
    if conflict_id not in text:
        return f"{text} (Conflict {conflict_id})"
    return f"{text} (Resolution {resolution_choice})"


def _apply_request_clarification_statuses(
    requirements: list[RequirementNode],
    cards: list[ConflictCard],
    extra_target_ids: set[str] | None = None,
) -> tuple[list[RequirementNode], set[str]]:
    """Apply Request Clarification statuses consistently for both M5 gate paths.

    Direct conflict targets become Unclear + NeedsClarification. Genuine downstream
    affected requirements preserve their existing state and only move approval_status
    to NeedsClarification. Descriptions, quotes, IDs, and dependency edges are untouched.
    """
    direct_ids: set[str] = set()
    downstream_ids: set[str] = set()
    for card in cards:
        affected = list(card.affected_requirement_ids)
        if affected:
            direct_ids.add(affected[0])
        for rid in [*affected[1:], *card.downstream_impact]:
            downstream_ids.add(rid)
    downstream_ids -= direct_ids
    extra_ids = set(extra_target_ids or set()) - direct_ids - downstream_ids

    touched_ids: set[str] = set()
    clarified: list[RequirementNode] = []
    for req in requirements:
        rid = req.requirement_id
        if rid in direct_ids:
            clarified.append(
                req.model_copy(
                    update={"state": "Unclear", "approval_status": "NeedsClarification"}
                )
            )
            touched_ids.add(rid)
        elif rid in downstream_ids:
            clarified.append(
                req.model_copy(update={"approval_status": "NeedsClarification"})
            )
            touched_ids.add(rid)
        elif rid in extra_ids:
            if req.state == "Conflict":
                clarified.append(
                    req.model_copy(
                        update={"state": "Unclear", "approval_status": "NeedsClarification"}
                    )
                )
            else:
                clarified.append(
                    req.model_copy(update={"approval_status": "NeedsClarification"})
                )
            touched_ids.add(rid)
        else:
            clarified.append(req)
    return clarified, touched_ids


def _attach_request_clarification_evidence(
    requirements: list[RequirementNode],
    cards: list[ConflictCard],
    lines: list[ScopeDiffLine],
    touched_ids: set[str],
) -> list[RequirementNode]:
    quotes_by_id: dict[str, list[str]] = {}

    def add_quote(requirement_id: str | None, quote: str, verified: bool) -> None:
        if (
            requirement_id
            and requirement_id in touched_ids
            and verified
            and (quote or "").strip()
        ):
            quotes_by_id.setdefault(requirement_id, []).append(quote)

    for card in cards:
        primary_id = (
            card.affected_requirement_ids[0] if card.affected_requirement_ids else None
        )
        add_quote(primary_id, card.new_client_statement, card.new_quote_verified)

    for line in lines:
        if line.change_type in ("modified", "conflicting"):
            add_quote(line.requirement_id, line.source_quote, line.quote_verified)

    updated_requirements: list[RequirementNode] = []
    for requirement in requirements:
        updated = requirement
        for quote in quotes_by_id.get(requirement.requirement_id, []):
            updated, _ = append_verified_quote(updated, quote, True)
        updated_requirements.append(updated)
    return updated_requirements


def validate_pending_diff_metadata(context: SharedProjectContext) -> None:
    """Ensure pending diff version metadata matches the current context version."""
    pending = context.pending_diff
    if pending is None:
        return
    expected_base = context.version
    expected_proposed = context.version + 1
    expected_diff_id = f"DIFF-{expected_proposed:02d}"
    mismatches: list[str] = []
    if pending.base_version != expected_base:
        mismatches.append(f"base_version {pending.base_version} != {expected_base}")
    if pending.proposed_version != expected_proposed:
        mismatches.append(f"proposed_version {pending.proposed_version} != {expected_proposed}")
    if pending.diff_id != expected_diff_id:
        mismatches.append(f"diff_id {pending.diff_id!r} != {expected_diff_id!r}")
    if mismatches:
        raise ValidationConflictError(
            message=(
                "Pending Scope Diff metadata is stale and does not match current context version: "
                + "; ".join(mismatches)
            ),
            code="STALE_PENDING_DIFF",
            details={
                "expected": {
                    "base_version": expected_base,
                    "proposed_version": expected_proposed,
                    "diff_id": expected_diff_id,
                },
                "actual": {
                    "base_version": pending.base_version,
                    "proposed_version": pending.proposed_version,
                    "diff_id": pending.diff_id,
                },
            },
        )


def rebase_pending_diff(
    pending_diff: ScopeDiffProposal,
    requirements: list[RequirementNode],
    new_version: int,
) -> ScopeDiffProposal:
    """Rebase staged pending diff metadata onto new_version while preserving staged work."""
    req_by_id = {r.requirement_id: r.model_copy(deep=True) for r in requirements}
    old_proposed = {
        r.requirement_id: r.model_copy(deep=True) for r in pending_diff.proposed_requirements
    }
    staged_lines: list[ScopeDiffLine] = []
    for line in pending_diff.lines:
        if line.change_type not in ("added", "modified", "removed", "conflicting"):
            continue
        cur = req_by_id.get(line.requirement_id)
        if line.change_type in ("modified", "removed") and cur is not None:
            line = line.model_copy(
                update={
                    "previous_text": cur.description,
                    "previous_state": cur.state,
                }
            )
        staged_lines.append(line)

    staged_ids = {line.requirement_id for line in staged_lines}
    proposed_map = {rid: r.model_copy(deep=True) for rid, r in req_by_id.items()}
    for line in staged_lines:
        rid = line.requirement_id
        if line.change_type in ("added", "modified"):
            if rid in old_proposed:
                proposed_map[rid] = old_proposed[rid].model_copy(deep=True)
        elif line.change_type == "removed":
            proposed_map.pop(rid, None)
        elif line.change_type == "conflicting":
            if rid not in proposed_map and rid in old_proposed:
                proposed_map[rid] = old_proposed[rid].model_copy(deep=True)

    lines = list(staged_lines)
    for rid, requirement in sorted(req_by_id.items()):
        if rid in staged_ids:
            continue
        lines.append(
            ScopeDiffLine(
                requirement_id=rid,
                title=requirement.title,
                change_type="unchanged",
                previous_text=requirement.description,
                proposed_text=requirement.description,
                previous_state=requirement.state,
                proposed_state=requirement.state,
                source_quote=requirement.source_quote,
                quote_verified=requirement.quote_verified,
                downstream_impact=[],
            )
        )

    summary = {
        kind: sum(1 for line in lines if line.change_type == kind)
        for kind in ("added", "modified", "removed", "conflicting", "unchanged")
    }
    proposed_version = new_version + 1
    return ScopeDiffProposal(
        diff_id=f"DIFF-{proposed_version:02d}",
        base_version=new_version,
        proposed_version=proposed_version,
        source_input_id=pending_diff.source_input_id,
        workflow_stage=pending_diff.workflow_stage,
        lines=lines,
        summary=summary,
        proposed_requirements=sorted(
            proposed_map.values(), key=lambda requirement: requirement.requirement_id
        ),
        clarification_note=pending_diff.clarification_note,
    )


def run_m5_diff_gate(req: DiffRequest) -> DiffResponse:
    """Module 5: 8-step Scope-as-a-Pull-Request diff computation & human approval gate."""
    ctx = req.project_context
    validate_pending_diff_metadata(ctx)
    diff = compute_diff_from_context(ctx)

    if req.action == "compute":
        updated_ctx = ctx.model_copy(update={"pending_diff": diff})
        return DiffResponse(
            project_context=updated_ctx,
            scope_diff=diff,
            snapshot_created=None,
            bqs=compute_bqs(updated_ctx),
            assumption_meter=compute_assumption_meter(updated_ctx),
        )

    if req.gate_decision is None:
        raise BriefReadyError(
            code="GATE_DECISION_REQUIRED",
            message="gate_decision is required when action='apply_gate'.",
            status_code=422,
        )

    gate = req.gate_decision
    now = utc_now_iso()
    new_reqs: list[RequirementNode] = [r.model_copy(deep=True) for r in ctx.requirements]
    new_conflicts: list[ConflictCard] = [c.model_copy(deep=True) for c in ctx.conflicts]
    new_decisions: list[DecisionRecord] = list(ctx.decisions)
    new_activities: list[ActivityEntry] = list(ctx.activity_log)

    if gate.action == "KeepPrevious":
        # Reject staged changes, preserve previous approved state, and restore the pre-conflict state.
        open_primary_cards: dict[str, ConflictCard] = {}
        resolved_cards: list[ConflictCard] = []
        restored_conflicts: list[ConflictCard] = []
        for c in new_conflicts:
            if c.status == "Open":
                if c.affected_requirement_ids:
                    open_primary_cards.setdefault(c.affected_requirement_ids[0], c)
                resolved_card = c.model_copy(
                    update={
                        "status": "Resolved",
                        "resolution_choice": "KeepApproved",
                        "resolved_by": gate.reviewer,
                        "resolved_at": now,
                    }
                )
                resolved_cards.append(resolved_card)
                restored_conflicts.append(resolved_card)
            else:
                restored_conflicts.append(c)

        restored_reqs: list[RequirementNode] = []
        for r in new_reqs:
            if r.state == "Conflict":
                restored_state = infer_previous_state(
                    r, ctx, open_primary_cards.get(r.requirement_id)
                )
                restored_reqs.append(r.model_copy(update={"state": restored_state}))
            else:
                restored_reqs.append(r)

        conflict_audit = [f"{card.conflict_id}=KeepApproved" for card in resolved_cards]
        for card in resolved_cards:
            primary_id = (
                card.affected_requirement_ids[0] if card.affected_requirement_ids else None
            )
            rationale = _complete_conflict_rationale(
                card.conflict_id, "KeepApproved", gate.note, gate.note
            )
            new_decisions.append(
                DecisionRecord(
                    decision_id=f"DEC-{len(new_decisions) + 1:03d}",
                    requirement_id=primary_id or "CONFLICT",
                    alternatives=[
                        "AdoptNew",
                        "KeepApproved",
                        "MergeCustom",
                        "RequestClarification",
                    ],
                    selected_option="Conflict Resolution: KeepApproved",
                    rationale=rationale,
                    owner=gate.reviewer,
                    timestamp=now,
                    priority_score=1.0,
                    conflict_id=card.conflict_id,
                    resolution_choice="KeepApproved",
                    downstream_impact=list(card.downstream_impact),
                )
            )

        new_version = ctx.version + (1 if resolved_cards else 0)
        summary_parts = [f"Kept previous approved version v{ctx.version}."]
        if conflict_audit:
            summary_parts.append(
                "Conflict resolutions: " + ", ".join(conflict_audit) + "."
            )
        if gate.note:
            summary_parts.append(gate.note)
        closed_diff = diff.model_copy(
            update={"workflow_stage": "KeptPrevious", "proposed_version": new_version}
        )
        updated_ctx = ctx.model_copy(
            update={
                "version": new_version,
                "updated_at": now,
                "requirements": restored_reqs,
                "conflicts": restored_conflicts,
                "decisions": new_decisions,
                "pending_diff": None,
                "activity_log": [
                    *new_activities,
                    ActivityEntry(
                        activity_id=f"ACT-{len(new_activities) + 1:03d}",
                        module="M5 Approval Gate",
                        summary=" ".join(summary_parts),
                        actor=gate.reviewer,
                    ),
                ],
            }
        )
        snapshot_created: VersionSnapshot | None = None
        if resolved_cards:
            snapshot_created = build_snapshot(
                updated_ctx,
                trigger_action="M5_KEEP_PREVIOUS",
                summary=(
                    f"Kept previous requirement state; resolved conflicts: "
                    f"{', '.join(conflict_audit)} (v{new_version})."
                ),
            )
            updated_ctx = updated_ctx.model_copy(
                update={"snapshots": [*ctx.snapshots, snapshot_created]}
            )
        return DiffResponse(
            project_context=updated_ctx,
            scope_diff=closed_diff,
            snapshot_created=snapshot_created,
            bqs=compute_bqs(updated_ctx),
            assumption_meter=compute_assumption_meter(updated_ctx),
        )

    if gate.action == "RequestClarification":
        targeted_resolutions = _validate_conflict_resolutions(
            new_conflicts, gate.conflict_resolutions
        )
        targeted_conflict_ids = (
            set(targeted_resolutions)
            if targeted_resolutions
            else {c.conflict_id for c in new_conflicts if c.status == "Open"}
        )
        clarified_reqs: list[RequirementNode] = []
        clarified_conflicts: list[ConflictCard] = []
        resolved_cards: list[ConflictCard] = []
        for c in new_conflicts:
            if c.status == "Open" and c.conflict_id in targeted_conflict_ids:
                resolved_card = c.model_copy(
                    update={
                        "status": "Resolved",
                        "resolution_choice": "RequestClarification",
                        "resolved_by": gate.reviewer,
                        "resolved_at": now,
                    }
                )
                resolved_cards.append(resolved_card)
                clarified_conflicts.append(resolved_card)
            else:
                clarified_conflicts.append(c)
        extra_clarification_ids = set(gate.approved_req_ids) | set(gate.rejected_req_ids)
        added_line_ids = {
            line.requirement_id for line in diff.lines if line.change_type == "added"
        }
        extra_clarification_ids -= added_line_ids
        clarified_reqs, touched_clarification_ids = (
            _apply_request_clarification_statuses(
                new_reqs, resolved_cards, extra_clarification_ids
            )
        )
        clarified_reqs = _attach_request_clarification_evidence(
            clarified_reqs, resolved_cards, diff.lines, touched_clarification_ids
        )

        for card in resolved_cards:
            res = targeted_resolutions.get(card.conflict_id)
            raw_rationale = (res.rationale if res is not None and res.rationale else gate.note) or ""
            rationale = _complete_conflict_rationale(
                card.conflict_id, "RequestClarification", raw_rationale, gate.note
            )
            owner = res.owner if res is not None and res.owner else gate.reviewer
            primary_id = (
                card.affected_requirement_ids[0] if card.affected_requirement_ids else None
            )
            new_decisions.append(
                DecisionRecord(
                    decision_id=f"DEC-{len(new_decisions) + 1:03d}",
                    requirement_id=primary_id or "CONFLICT",
                    alternatives=[
                        "AdoptNew",
                        "KeepApproved",
                        "MergeCustom",
                        "RequestClarification",
                    ],
                    selected_option="Conflict Resolution: RequestClarification",
                    rationale=rationale,
                    owner=owner,
                    timestamp=now,
                    priority_score=1.0,
                    conflict_id=card.conflict_id,
                    resolution_choice="RequestClarification",
                    downstream_impact=list(card.downstream_impact),
                )
            )
        conflict_audit = [
            f"{card.conflict_id}=RequestClarification" for card in resolved_cards
        ]
        new_version = ctx.version + (1 if resolved_cards else 0)
        clar_diff = diff.model_copy(
            update={
                "workflow_stage": "ClarificationRequested",
                "clarification_note": gate.note or "Client clarification requested",
            }
        )
        if resolved_cards:
            clar_diff = rebase_pending_diff(clar_diff, clarified_reqs, new_version)
        summary_parts = [f"Requested client clarification on diff {diff.diff_id}."]
        if conflict_audit:
            summary_parts.append(
                "Conflict resolutions: " + ", ".join(conflict_audit) + "."
            )
        updated_ctx = ctx.model_copy(
            update={
                "version": new_version,
                "updated_at": now,
                "requirements": clarified_reqs,
                "conflicts": clarified_conflicts,
                "decisions": new_decisions,
                "pending_diff": clar_diff,
                "activity_log": [
                    *new_activities,
                    ActivityEntry(
                        activity_id=f"ACT-{len(new_activities) + 1:03d}",
                        module="M5 Approval Gate",
                        summary=" ".join(summary_parts),
                        actor=gate.reviewer,
                    ),
                ],
            }
        )
        snapshot_created: VersionSnapshot | None = None
        if resolved_cards:
            snapshot_created = build_snapshot(
                updated_ctx,
                trigger_action="M5_REQUEST_CLARIFICATION",
                summary=(
                    f"Requested clarification; resolved conflicts: "
                    f"{', '.join(conflict_audit)} (v{new_version})."
                ),
            )
            updated_ctx = updated_ctx.model_copy(
                update={"snapshots": [*ctx.snapshots, snapshot_created]}
            )
        return DiffResponse(
            project_context=updated_ctx,
            scope_diff=clar_diff,
            snapshot_created=snapshot_created,
            bqs=compute_bqs(updated_ctx),
            assumption_meter=compute_assumption_meter(updated_ctx),
        )

    # gate.action == "ApproveMerge"
    res_map = _validate_conflict_resolutions(new_conflicts, gate.conflict_resolutions)
    open_ids = {c.conflict_id for c in new_conflicts if c.status == "Open"}
    resolving_ids = set(res_map)
    unresolved_ids = sorted(open_ids - resolving_ids)
    if unresolved_ids and (
        not resolving_ids or gate.approved_req_ids or gate.rejected_req_ids
    ):
        raise ValidationConflictError(
            message=f"Cannot merge while open conflicts remain unresolved: {', '.join(unresolved_ids)}",
            code="UNRESOLVED_CONFLICTS_ON_MERGE",
            details={"unresolved_conflict_ids": unresolved_ids},
        )

    # Step 6: Resolve Conflicts explicitly
    line_by_req = {l.requirement_id: l for l in diff.lines}
    req_by_id = {r.requirement_id: r for r in new_reqs}
    clarification_ids: set[str] = set()
    clarification_cards: list[ConflictCard] = []
    resolved_conflict_audit: list[str] = []

    for idx, c in enumerate(new_conflicts):
        if c.status == "Open" and c.conflict_id in res_map:
            res = res_map[c.conflict_id]
            primary_id = c.affected_requirement_ids[0] if c.affected_requirement_ids else None
            if res.resolution == "RequestClarification":
                clarification_cards.append(c)
                if primary_id:
                    clarification_ids.add(primary_id)
            elif primary_id and primary_id in req_by_id:
                cur_req = req_by_id[primary_id]
                diff_line = line_by_req.get(primary_id)
                if res.resolution == "AdoptNew":
                    new_desc = (diff_line.proposed_text if diff_line and diff_line.proposed_text else c.new_client_statement)
                    next_v = cur_req.version + 1
                    rev = RequirementRevision(
                        version=next_v,
                        title=cur_req.title,
                        description=new_desc,
                        state="Confirmed",
                        approval_status="Approved",
                        source_quote=c.new_client_statement,
                        quote_verified=c.new_quote_verified,
                        changed_at=now,
                        change_reason=f"Conflict {c.conflict_id} merged (AdoptNew): {res.rationale}",
                    )
                    req_by_id[primary_id] = cur_req.model_copy(
                        update={
                            "description": new_desc,
                            "source_quote": c.new_client_statement,
                            "source_input_id": c.new_input_id,
                            "quote_verified": c.new_quote_verified,
                            "state": "Confirmed",
                            "approval_status": "Approved",
                            "version": next_v,
                            "history": [*cur_req.history, rev],
                        }
                    )
                elif res.resolution == "KeepApproved":
                    restored_state = infer_previous_state(cur_req, ctx, c)
                    req_by_id[primary_id] = cur_req.model_copy(
                        update={"state": restored_state}
                    )
                elif res.resolution == "MergeCustom":
                    merged_txt = (res.custom_merged_text or "").strip()
                    if not merged_txt:
                        raise BriefReadyError(
                            code="CUSTOM_MERGE_TEXT_REQUIRED",
                            message=f"custom_merged_text required for MergeCustom on {c.conflict_id}",
                            status_code=422,
                        )
                    next_v = cur_req.version + 1
                    rev = RequirementRevision(
                        version=next_v,
                        title=cur_req.title,
                        description=merged_txt,
                        state="Confirmed",
                        approval_status="Approved",
                        source_quote=c.new_client_statement,
                        quote_verified=c.new_quote_verified,
                        changed_at=now,
                        change_reason=f"Conflict {c.conflict_id} merged (Custom): {res.rationale}",
                    )
                    req_by_id[primary_id] = cur_req.model_copy(
                        update={
                            "description": merged_txt,
                            "state": "Confirmed",
                            "approval_status": "Approved",
                            "version": next_v,
                            "history": [*cur_req.history, rev],
                        }
                    )

            new_conflicts[idx] = c.model_copy(
                update={
                    "status": "Resolved",
                    "resolution_choice": res.resolution,
                    "custom_merged_text": res.custom_merged_text,
                    "resolved_by": res.owner or gate.reviewer,
                    "resolved_at": now,
                }
            )
            resolved_conflict_audit.append(f"{c.conflict_id}={res.resolution}")
            decision_rationale = _complete_conflict_rationale(
                c.conflict_id, res.resolution, res.rationale
            )
            new_decisions.append(
                DecisionRecord(
                    decision_id=f"DEC-{len(new_decisions) + 1:03d}",
                    requirement_id=primary_id or "CONFLICT",
                    alternatives=["AdoptNew", "KeepApproved", "MergeCustom", "RequestClarification"],
                    selected_option=f"Conflict Resolution: {res.resolution}",
                    rationale=decision_rationale,
                    owner=res.owner or gate.reviewer,
                    timestamp=now,
                    priority_score=1.0,
                    conflict_id=c.conflict_id,
                    resolution_choice=res.resolution,
                    downstream_impact=list(c.downstream_impact),
                )
            )

    if clarification_cards:
        clarified_requirement_list, touched_clarification_ids = (
            _apply_request_clarification_statuses(
                list(req_by_id.values()), clarification_cards
            )
        )
        clarified_requirement_list = _attach_request_clarification_evidence(
            clarified_requirement_list,
            clarification_cards,
            diff.lines,
            touched_clarification_ids,
        )
        req_by_id = {r.requirement_id: r for r in clarified_requirement_list}
        clarification_ids.update(touched_clarification_ids)

    # Apply proposed additions / modifications / removals that were explicitly approved
    proposed_map = {r.requirement_id: r for r in diff.proposed_requirements}
    approved_set = set(gate.approved_req_ids)
    rejected_set = set(gate.rejected_req_ids)

    # Handle only explicitly approved staged additions / modifications / removals.
    # An empty approved_req_ids list must never imply "approve everything".
    for line in diff.lines:
        rid = line.requirement_id
        if rid in rejected_set:
            if rid in req_by_id and line.change_type != "added":
                req_by_id[rid] = req_by_id[rid].model_copy(update={"approval_status": "Rejected"})
            continue

        if line.change_type == "added":
            if rid in approved_set and rid in proposed_map:
                added_node = proposed_map[rid]
                if not added_node.quote_verified and added_node.state != "Missing":
                    raise ValidationConflictError(
                        message=f"Cannot approve {rid}: source quote is unverified.",
                        code="UNVERIFIED_QUOTE_APPROVAL_BLOCKED",
                    )
                req_by_id[rid] = added_node.model_copy(
                    update={"state": "Confirmed", "approval_status": "Approved"}
                )
        elif line.change_type == "modified" and rid in approved_set and rid in proposed_map:
            prop_node = proposed_map[rid]
            if not prop_node.quote_verified and prop_node.state != "Missing":
                raise ValidationConflictError(
                    message=f"Cannot approve {rid}: source quote is unverified.",
                    code="UNVERIFIED_QUOTE_APPROVAL_BLOCKED",
                )
            cur = req_by_id.get(rid)
            next_v = (cur.version + 1) if cur else 1
            rev = RequirementRevision(
                version=next_v,
                title=prop_node.title,
                description=prop_node.description,
                state="Confirmed",
                approval_status="Approved",
                source_quote=prop_node.source_quote,
                quote_verified=prop_node.quote_verified,
                changed_at=now,
                change_reason=f"Approved via Scope Diff {diff.diff_id}",
            )
            req_by_id[rid] = prop_node.model_copy(
                update={
                    "state": "Confirmed",
                    "approval_status": "Approved",
                    "version": next_v,
                    "history": [*(cur.history if cur else []), rev],
                }
            )
        elif line.change_type == "removed" and rid in approved_set:
            req_by_id.pop(rid, None)

    # Also apply explicit direct approvals requested on unchanged/pending confirmed items
    for rid in approved_set:
        if rid in clarification_ids:
            continue
        if rid in req_by_id:
            r = req_by_id[rid]
            if r.approval_status != "Approved":
                if r.state == "Missing":
                    raise ValidationConflictError(
                        message=f"Cannot approve Missing requirement {rid} without resolving it first.",
                        code="INVALID_APPROVAL_TRANSITION",
                    )
                if not r.quote_verified:
                    raise ValidationConflictError(
                        message=f"Cannot approve {rid}: verbatim source quote is unverified.",
                        code="UNVERIFIED_QUOTE_APPROVAL_BLOCKED",
                    )
                req_by_id[rid] = r.model_copy(
                    update={"state": "Confirmed", "approval_status": "Approved"}
                )

    merged_reqs = sorted(req_by_id.values(), key=lambda x: x.requirement_id)
    new_version = ctx.version + 1
    merged_diff = diff.model_copy(update={"workflow_stage": "Merged", "proposed_version": new_version})

    # Preserve unselected staged additions/modifications/removals so a partial merge
    # leaves remaining work available for subsequent review instead of discarding it.
    resolved_conflict_ids = {
        c.conflict_id for c in new_conflicts if c.status == "Resolved"
    }

    def _line_resolved(line: ScopeDiffLine) -> bool:
        rid = line.requirement_id
        if rid in rejected_set:
            return True
        if line.change_type in ("added", "modified"):
            return rid in approved_set and rid in proposed_map
        if line.change_type == "removed":
            return rid in approved_set
        if line.change_type == "conflicting":
            return bool(line.conflict_id and line.conflict_id in resolved_conflict_ids)
        return True

    remaining_staged_lines = [
        line
        for line in diff.lines
        if line.change_type in ("added", "modified", "removed", "conflicting")
        and not _line_resolved(line)
    ]

    pending_remaining: ScopeDiffProposal | None = None
    if remaining_staged_lines:
        remaining_line_ids = {l.requirement_id for l in remaining_staged_lines}
        proposed_requirements_map = {
            r.requirement_id: r.model_copy(deep=True) for r in merged_reqs
        }
        for line in remaining_staged_lines:
            rid = line.requirement_id
            if line.change_type in ("added", "modified") and rid in proposed_map:
                proposed_requirements_map[rid] = proposed_map[rid].model_copy(deep=True)
            elif line.change_type == "removed":
                proposed_requirements_map.pop(rid, None)

        remaining_lines = list(remaining_staged_lines)
        for r in merged_reqs:
            if r.requirement_id in remaining_line_ids:
                continue
            remaining_lines.append(
                ScopeDiffLine(
                    requirement_id=r.requirement_id,
                    title=r.title,
                    change_type="unchanged",
                    previous_text=r.description,
                    proposed_text=r.description,
                    previous_state=r.state,
                    proposed_state=r.state,
                    source_quote=r.source_quote,
                    quote_verified=r.quote_verified,
                    downstream_impact=[],
                )
            )

        remaining_summary = {
            "added": sum(1 for l in remaining_lines if l.change_type == "added"),
            "modified": sum(1 for l in remaining_lines if l.change_type == "modified"),
            "removed": sum(1 for l in remaining_lines if l.change_type == "removed"),
            "conflicting": sum(1 for l in remaining_lines if l.change_type == "conflicting"),
            "unchanged": sum(1 for l in remaining_lines if l.change_type == "unchanged"),
        }
        pending_remaining = ScopeDiffProposal(
            diff_id=f"DIFF-{new_version + 1:02d}",
            base_version=new_version,
            proposed_version=new_version + 1,
            source_input_id=diff.source_input_id,
            workflow_stage="DiffGenerated",
            lines=remaining_lines,
            summary=remaining_summary,
            proposed_requirements=sorted(
                proposed_requirements_map.values(), key=lambda r: r.requirement_id
            ),
        )

    summary_parts = [f"Merged Scope Diff {diff.diff_id} -> v{new_version}."]
    if remaining_staged_lines:
        summary_parts.append(
            f"{len(remaining_staged_lines)} staged change(s) preserved for review."
        )
    if resolved_conflict_audit:
        summary_parts.append(
            "Conflict resolutions: " + ", ".join(resolved_conflict_audit) + "."
        )
    if gate.note:
        summary_parts.append(gate.note)

    updated_ctx = ctx.model_copy(
        update={
            "version": new_version,
            "updated_at": now,
            "requirements": merged_reqs,
            "conflicts": new_conflicts,
            "decisions": new_decisions,
            "pending_diff": pending_remaining,
            "activity_log": [
                *new_activities,
                ActivityEntry(
                    activity_id=f"ACT-{len(new_activities) + 1:03d}",
                    module="M5 Approval Gate",
                    summary=" ".join(summary_parts),
                    actor=gate.reviewer,
                ),
            ],
        }
    )

    snapshot_summary = (
        f"Merged {diff.diff_id} into v{new_version} ({len(merged_reqs)} requirements)."
    )
    if resolved_conflict_audit:
        snapshot_summary += (
            " Conflict resolutions: " + ", ".join(resolved_conflict_audit) + "."
        )
    snapshot = build_snapshot(
        updated_ctx,
        trigger_action="M5_APPROVE_MERGE",
        summary=snapshot_summary,
    )
    updated_ctx = updated_ctx.model_copy(update={"snapshots": [*ctx.snapshots, snapshot]})

    return DiffResponse(
        project_context=updated_ctx,
        scope_diff=merged_diff,
        snapshot_created=snapshot,
        bqs=compute_bqs(updated_ctx),
        assumption_meter=compute_assumption_meter(updated_ctx),
    )
