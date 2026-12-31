from __future__ import annotations

from app.core.exceptions import BriefReadyError, ValidationConflictError
from app.models.schemas import (
    ActivityEntry,
    ConflictCard,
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
from app.services.metrics import build_snapshot, compute_assumption_meter, compute_bqs


def compute_diff_from_context(context: SharedProjectContext) -> ScopeDiffProposal:
    """Compute or refresh a ScopeDiffProposal comparing current approved baseline vs. pending changes."""
    if context.pending_diff is not None:
        return context.pending_diff

    lines: list[ScopeDiffLine] = []
    open_conflict_map: dict[str, ConflictCard] = {}
    for c in context.conflicts:
        if c.status == "Open":
            for rid in c.affected_requirement_ids:
                open_conflict_map.setdefault(rid, c)

    for r in context.requirements:
        c_card = open_conflict_map.get(r.requirement_id)
        if r.state == "Conflict" or c_card is not None:
            lines.append(
                ScopeDiffLine(
                    requirement_id=r.requirement_id,
                    title=r.title,
                    change_type="conflicting",
                    previous_text=r.description,
                    proposed_text=c_card.new_client_statement if c_card else r.description,
                    previous_state=r.state,
                    proposed_state="Conflict",
                    source_quote=c_card.new_client_statement if c_card else r.source_quote,
                    quote_verified=c_card.new_quote_verified if c_card else r.quote_verified,
                    downstream_impact=get_downstream_dependents(r.requirement_id, context.requirements),
                    conflict_id=c_card.conflict_id if c_card else None,
                )
            )
        elif r.approval_status == "Pending":
            lines.append(
                ScopeDiffLine(
                    requirement_id=r.requirement_id,
                    title=r.title,
                    change_type="modified",
                    previous_text=r.description,
                    proposed_text=r.description,
                    previous_state=r.state,
                    proposed_state=r.state,
                    source_quote=r.source_quote,
                    quote_verified=r.quote_verified,
                    downstream_impact=get_downstream_dependents(r.requirement_id, context.requirements),
                )
            )
        else:
            lines.append(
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


def run_m5_diff_gate(req: DiffRequest) -> DiffResponse:
    """Module 5: 8-step Scope-as-a-Pull-Request diff computation & human approval gate."""
    ctx = req.project_context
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
        restored_conflicts: list[ConflictCard] = []
        for c in new_conflicts:
            if c.status == "Open":
                if c.affected_requirement_ids:
                    open_primary_cards.setdefault(c.affected_requirement_ids[0], c)
                restored_conflicts.append(
                    c.model_copy(
                        update={
                            "status": "Resolved",
                            "resolution_choice": "KeepApproved",
                            "resolved_by": gate.reviewer,
                            "resolved_at": now,
                        }
                    )
                )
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

        closed_diff = diff.model_copy(update={"workflow_stage": "KeptPrevious"})
        updated_ctx = ctx.model_copy(
            update={
                "updated_at": now,
                "requirements": restored_reqs,
                "conflicts": restored_conflicts,
                "pending_diff": None,
                "activity_log": [
                    *new_activities,
                    ActivityEntry(
                        activity_id=f"ACT-{len(new_activities) + 1:03d}",
                        module="M5 Approval Gate",
                        summary=f"Kept previous approved version v{ctx.version}. {gate.note}".strip(),
                        actor=gate.reviewer,
                    ),
                ],
            }
        )
        return DiffResponse(
            project_context=updated_ctx,
            scope_diff=closed_diff,
            snapshot_created=None,
            bqs=compute_bqs(updated_ctx),
            assumption_meter=compute_assumption_meter(updated_ctx),
        )

    if gate.action == "RequestClarification":
        clarified_reqs: list[RequirementNode] = []
        clarified_conflicts: list[ConflictCard] = []
        target_ids = set(gate.approved_req_ids) | set(gate.rejected_req_ids)
        for c in new_conflicts:
            if c.status == "Open":
                target_ids.update(c.affected_requirement_ids)
                clarified_conflicts.append(
                    c.model_copy(
                        update={
                            "status": "Resolved",
                            "resolution_choice": "RequestClarification",
                            "resolved_by": gate.reviewer,
                            "resolved_at": now,
                        }
                    )
                )
            else:
                clarified_conflicts.append(c)
        for r in new_reqs:
            if r.requirement_id in target_ids:
                if r.state == "Conflict":
                    clarified_reqs.append(
                        r.model_copy(
                            update={"state": "Unclear", "approval_status": "NeedsClarification"}
                        )
                    )
                else:
                    clarified_reqs.append(
                        r.model_copy(update={"approval_status": "NeedsClarification"})
                    )
            else:
                clarified_reqs.append(r)
        clar_diff = diff.model_copy(
            update={"workflow_stage": "ClarificationRequested", "clarification_note": gate.note or "Client clarification requested"}
        )
        updated_ctx = ctx.model_copy(
            update={
                "updated_at": now,
                "requirements": clarified_reqs,
                "conflicts": clarified_conflicts,
                "pending_diff": clar_diff,
                "activity_log": [
                    *new_activities,
                    ActivityEntry(
                        activity_id=f"ACT-{len(new_activities) + 1:03d}",
                        module="M5 Approval Gate",
                        summary=f"Requested client clarification on diff {diff.diff_id}.",
                        actor=gate.reviewer,
                    ),
                ],
            }
        )
        return DiffResponse(
            project_context=updated_ctx,
            scope_diff=clar_diff,
            snapshot_created=None,
            bqs=compute_bqs(updated_ctx),
            assumption_meter=compute_assumption_meter(updated_ctx),
        )

    # gate.action == "ApproveMerge"
    res_map = {r.conflict_id: r for r in gate.conflict_resolutions}
    open_conflicts = [c for c in new_conflicts if c.status == "Open"]
    unresolved_ids = [c.conflict_id for c in open_conflicts if c.conflict_id not in res_map]
    if unresolved_ids:
        raise ValidationConflictError(
            message=f"Cannot merge while open conflicts remain unresolved: {', '.join(unresolved_ids)}",
            code="UNRESOLVED_CONFLICTS_ON_MERGE",
            details={"unresolved_conflict_ids": unresolved_ids},
        )

    # Step 6: Resolve Conflicts explicitly
    line_by_req = {l.requirement_id: l for l in diff.lines}
    req_by_id = {r.requirement_id: r for r in new_reqs}
    clarification_ids: set[str] = set()

    for idx, c in enumerate(new_conflicts):
        if c.status == "Open" and c.conflict_id in res_map:
            res = res_map[c.conflict_id]
            primary_id = c.affected_requirement_ids[0] if c.affected_requirement_ids else None
            if primary_id and primary_id in req_by_id:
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
                else:  # RequestClarification
                    if primary_id:
                        clarification_ids.add(primary_id)
                    req_by_id[primary_id] = cur_req.model_copy(
                        update={
                            "approval_status": "NeedsClarification",
                            "state": "Unclear" if cur_req.state == "Conflict" else cur_req.state,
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
            new_decisions.append(
                DecisionRecord(
                    decision_id=f"DEC-{len(new_decisions) + 1:03d}",
                    requirement_id=primary_id or "CONFLICT",
                    alternatives=["AdoptNew", "KeepApproved", "MergeCustom", "RequestClarification"],
                    selected_option=f"Conflict Resolution: {res.resolution}",
                    rationale=res.rationale,
                    owner=res.owner or gate.reviewer,
                    timestamp=now,
                    priority_score=1.0,
                )
            )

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

    snapshot = build_snapshot(
        updated_ctx,
        trigger_action="M5_APPROVE_MERGE",
        summary=f"Merged {diff.diff_id} into v{new_version} ({len(merged_reqs)} requirements).",
    )
    updated_ctx = updated_ctx.model_copy(update={"snapshots": [*ctx.snapshots, snapshot]})

    return DiffResponse(
        project_context=updated_ctx,
        scope_diff=merged_diff,
        snapshot_created=snapshot,
        bqs=compute_bqs(updated_ctx),
        assumption_meter=compute_assumption_meter(updated_ctx),
    )
