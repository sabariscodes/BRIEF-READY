from __future__ import annotations

from typing import Any
from app.core.exceptions import BriefReadyError
from app.llm.gemini_client import LLMClientProtocol
from app.models.schemas import (
    ActivityEntry,
    ConflictCard,
    RawClientInput,
    ReconcileRequest,
    ReconcileResponse,
    RequirementCategory,
    RequirementNode,
    RequirementRevision,
    ScopeDiffLine,
    ScopeDiffProposal,
    utc_now_iso,
)
from app.services.evidence import verify_quote_against_text
from app.services.graph_engine import get_downstream_dependents
from app.services.requirement_integrity import (
    append_additional_evidence,
    append_verified_quote,
    evidence_matches_requirement,
    find_evidence_association,
    find_overlap_for_requirement,
    sanitize_new_requirement_dependencies,
    should_suppress_overlap,
)

_VALID_CATEGORIES: set[str] = {
    "functional",
    "non_functional",
    "role",
    "constraint",
    "deadline",
    "deliverable",
}


def _normalize_content(value: str | None) -> str:
    return " ".join((value or "").split()).casefold()


async def run_m4_reconcile(
    req: ReconcileRequest,
    llm: LLMClientProtocol,
) -> ReconcileResponse:
    """Module 4: Process follow-up client replies WITHOUT overwriting approved decisions."""
    ctx = req.project_context
    provider = getattr(llm, "provider_name", "AI")
    raw_result: dict[str, Any] = await llm.reconcile_reply(req.reply_text, ctx.requirements)
    changes = raw_result.get("changes")
    if not isinstance(changes, list):
        raise BriefReadyError(
            code="GROQ_SCHEMA_ERROR" if provider == "Groq" else "GEMINI_SCHEMA_ERROR",
            message=f"{provider} reconcile response missing 'changes' array.",
            status_code=502,
        )

    input_id = f"IN-{len(ctx.raw_inputs) + 1:02d}"
    reply_input = RawClientInput(input_id=input_id, kind="reply", text=req.reply_text)
    now = utc_now_iso()

    current_reqs: list[RequirementNode] = [r.model_copy(deep=True) for r in ctx.requirements]
    proposed_reqs: list[RequirementNode] = [r.model_copy(deep=True) for r in ctx.requirements]
    req_index = {r.requirement_id: idx for idx, r in enumerate(current_reqs)}
    used_ids = set(req_index.keys())
    next_seq = len(used_ids) + 1

    new_conflicts: list[ConflictCard] = []
    diff_lines: list[ScopeDiffLine] = []
    warnings: list[str] = []
    touched_ids: set[str] = set()
    added_nodes: list[RequirementNode] = []

    for ch in changes:
        if not isinstance(ch, dict):
            continue
        kind = str(ch.get("change_kind") or "modification").strip().lower()
        target_id = ch.get("target_requirement_id")
        target_id = str(target_id).strip() if target_id else None
        title = str(ch.get("title") or "Updated Requirement").strip()
        proposed_desc = str(ch.get("proposed_description") or title).strip()
        cat_raw = str(ch.get("category") or "functional").strip().lower()
        cat: RequirementCategory = cat_raw if cat_raw in _VALID_CATEGORIES else "functional"  # type: ignore[assignment]
        source_quote = str(ch.get("source_quote") or "").strip()
        raw_deps = ch.get("depends_on")
        deps = (
            [str(d).strip() for d in raw_deps if str(d).strip()]
            if isinstance(raw_deps, list)
            else []
        )
        conflict_expl = str(
            ch.get("conflict_explanation")
            or "Client reply conflicts with or modifies an earlier confirmed decision."
        ).strip()
        proposed_res = str(
            ch.get("proposed_resolution")
            or "Review both statements in Scope Diff and choose Approve Merge or Keep Previous Version."
        ).strip()

        quote_ok, quote_note = verify_quote_against_text(source_quote, req.reply_text)
        if not quote_ok:
            warnings.append(f"{target_id or title}: {quote_note}")

        bypass_overlap_matching = False
        if kind == "modification" and target_id and target_id in req_index and quote_ok and source_quote.strip():
            semantic_candidate = RequirementNode(
                requirement_id="__EVIDENCE__",
                title="",
                description=source_quote,
                category=cat,
                source_quote=source_quote,
                source_input_id=input_id,
                state="Unclear",
                approval_status="Pending",
                depends_on=[],
                implied_screens=0,
                implied_tables=0,
                version=1,
                quote_verified=True,
                review_flagged=False,
                verification_note=quote_note,
            )
            target_node = current_reqs[req_index[target_id]]
            if not evidence_matches_requirement(semantic_candidate, target_node):
                association = find_evidence_association(
                    semantic_candidate, current_reqs
                )
                if association is not None and association[0] != target_id:
                    reassigned_id, match_score, match_reason = association
                    warnings.append(
                        f"[MIS_TARGETED_UPDATE_REASSIGNED] Proposed modification '{title}' "
                        f"targeted {target_id} but verified evidence semantically matches "
                        f"{reassigned_id} ({match_reason}, score {match_score:.2f}); "
                        f"reassigned to {reassigned_id}."
                    )
                    target_id = reassigned_id
                else:
                    warnings.append(
                        f"[UNVERIFIED_TARGET_UPDATE] Proposed modification '{title}' for "
                        f"{target_id} has verified evidence that does not semantically match "
                        f"{target_id}; retained as a pending addition for human review."
                    )
                    kind = "addition"
                    target_id = None
                    bypass_overlap_matching = True

        if kind == "addition" or not target_id or target_id not in req_index:
            addition_pool = [*current_reqs, *added_nodes]
            candidate_deps = [d for d in deps if d in used_ids]
            candidate = RequirementNode(
                requirement_id="__NEW__",
                title=title,
                description=proposed_desc,
                category=cat,
                source_quote=source_quote,
                source_input_id=input_id,
                state="Confirmed" if quote_ok else "Unclear",
                approval_status="Pending",
                depends_on=candidate_deps,
                implied_screens=1,
                implied_tables=1 if "account" in proposed_desc.casefold() or "order" in proposed_desc.casefold() else 0,
                version=1,
                quote_verified=quote_ok,
                review_flagged=not quote_ok,
                verification_note=quote_note,
            )
            overlap = (
                None
                if bypass_overlap_matching
                else find_overlap_for_requirement(candidate, addition_pool)
            )
            if overlap is not None and should_suppress_overlap(overlap):
                matched = next(
                    (r for r in addition_pool if r.requirement_id == overlap.duplicate_of),
                    None,
                )
                matched_title = matched.title if matched else overlap.duplicate_of
                missing_note = (
                    "; existing Missing requirement was not regenerated"
                    if matched is not None and matched.state == "Missing"
                    else ""
                )
                evidence_note = ""
                if matched is not None:
                    updated_target, evidence_added = append_additional_evidence(
                        matched, candidate
                    )
                    if evidence_added:
                        if any(
                            r.requirement_id == updated_target.requirement_id
                            for r in current_reqs
                        ):
                            current_reqs = [
                                updated_target
                                if r.requirement_id == updated_target.requirement_id
                                else r
                                for r in current_reqs
                            ]
                        else:
                            added_nodes = [
                                updated_target
                                if r.requirement_id == updated_target.requirement_id
                                else r
                                for r in added_nodes
                            ]
                        proposed_reqs = [
                            updated_target
                            if r.requirement_id == updated_target.requirement_id
                            else r
                            for r in proposed_reqs
                        ]
                        evidence_note = (
                            f"; additional evidence recorded against "
                            f"{updated_target.requirement_id}"
                        )
                warnings.append(
                    f"[DUPLICATE_REQUIREMENT_SUPPRESSED] Proposed addition '{title}' "
                    f"duplicates {overlap.duplicate_of} ('{matched_title}') and was not "
                    f"added as a separate requirement{missing_note}{evidence_note}."
                )
                continue
            if overlap is not None:
                matched = next(
                    (r for r in addition_pool if r.requirement_id == overlap.duplicate_of),
                    None,
                )
                matched_title = matched.title if matched else overlap.duplicate_of
                warnings.append(
                    f"[OVERLAPPING_REQUIREMENT] Proposed addition '{title}' semantically "
                    f"overlaps {overlap.duplicate_of} ('{matched_title}', similarity "
                    f"{overlap.similarity:.2f}); kept pending for explicit human consolidation."
                )
            while f"REQ-{next_seq:02d}" in used_ids:
                next_seq += 1
            new_id = f"REQ-{next_seq:02d}"
            used_ids.add(new_id)
            next_seq += 1
            new_node = RequirementNode(
                requirement_id=new_id,
                title=title,
                description=proposed_desc,
                category=cat,
                source_quote=source_quote,
                source_input_id=input_id,
                state="Confirmed" if quote_ok else "Unclear",
                approval_status="Pending",
                depends_on=candidate_deps,
                implied_screens=1,
                implied_tables=1 if "account" in proposed_desc.casefold() or "order" in proposed_desc.casefold() else 0,
                version=1,
                quote_verified=quote_ok,
                review_flagged=not quote_ok,
                verification_note=quote_note,
                history=[
                    RequirementRevision(
                        version=1,
                        title=title,
                        description=proposed_desc,
                        state="Confirmed" if quote_ok else "Unclear",
                        approval_status="Pending",
                        source_quote=source_quote,
                        quote_verified=quote_ok,
                        changed_at=now,
                        change_reason=f"Proposed addition from client reply {input_id}",
                    )
                ],
            )
            cleaned_nodes, dependency_warnings = sanitize_new_requirement_dependencies(
                [new_node], addition_pool
            )
            new_node = cleaned_nodes[0]
            warnings.extend(dependency_warnings)
            added_nodes.append(new_node)
            proposed_reqs.append(new_node)
            diff_lines.append(
                ScopeDiffLine(
                    requirement_id=new_id,
                    title=title,
                    change_type="added",
                    previous_text=None,
                    proposed_text=proposed_desc,
                    previous_state=None,
                    proposed_state=new_node.state,
                    source_quote=source_quote,
                    quote_verified=quote_ok,
                    downstream_impact=[],
                    change_reason=f"New requirement from client reply {input_id}.",
                )
            )
            continue

        # Mapped to an existing requirement ID
        idx = req_index[target_id]
        existing_node = current_reqs[idx]
        touched_ids.add(target_id)
        downstream = get_downstream_dependents(target_id, current_reqs)

        # CRITICAL INVARIANT: Never silently overwrite an Approved or Confirmed requirement!
        is_protected = (
            existing_node.approval_status == "Approved"
            or existing_node.state == "Confirmed"
            or kind == "contradiction"
        )

        if is_protected:
            conflict_id = f"CONF-{len(ctx.conflicts) + len(new_conflicts) + 1:02d}"
            previous_state = existing_node.state
            if previous_state == "Conflict":
                previous_state = next(
                    (rev.state for rev in reversed(existing_node.history) if rev.state != "Conflict"),
                    previous_state,
                )
            # Lock classification state to Conflict while preserving approved description, version, and approval_status!
            current_reqs[idx] = existing_node.model_copy(
                update={"state": "Conflict"}
            )
            # Keep proposed_reqs entry showing conflict metadata without silently replacing approved text
            proposed_reqs[idx] = existing_node.model_copy(
                update={"state": "Conflict"}
            )
            card = ConflictCard(
                conflict_id=conflict_id,
                affected_requirement_ids=[target_id, *downstream],
                original_approved_statement=(
                    f"{existing_node.description} (quote: {existing_node.source_quote or existing_node.title})"
                ),
                new_client_statement=source_quote or proposed_desc,
                new_input_id=input_id,
                new_quote_verified=quote_ok,
                conflict_explanation=conflict_expl,
                downstream_impact=downstream,
                current_version=existing_node.version,
                previous_state=previous_state,
                proposed_resolution=proposed_res,
                status="Open",
            )
            new_conflicts.append(card)
            diff_lines.append(
                ScopeDiffLine(
                    requirement_id=target_id,
                    title=existing_node.title,
                    change_type="conflicting",
                    previous_text=existing_node.description,
                    proposed_text=proposed_desc,
                    previous_state=existing_node.state,
                    proposed_state="Conflict",
                    source_quote=source_quote,
                    quote_verified=quote_ok,
                    downstream_impact=downstream,
                    conflict_id=conflict_id,
                    change_reason=f"Conflict {conflict_id}: {conflict_expl}",
                )
            )
        elif kind == "removal":
            # Stage removal in proposed_reqs without deleting from current_reqs until human merges
            proposed_reqs = [r for r in proposed_reqs if r.requirement_id != target_id]
            diff_lines.append(
                ScopeDiffLine(
                    requirement_id=target_id,
                    title=existing_node.title,
                    change_type="removed",
                    previous_text=existing_node.description,
                    proposed_text=None,
                    previous_state=existing_node.state,
                    proposed_state=None,
                    source_quote=source_quote,
                    quote_verified=quote_ok,
                    downstream_impact=downstream,
                    change_reason=f"Removal proposed from client reply {input_id}.",
                )
            )
        else:
            quote_provided = bool(source_quote.strip())
            staged_quote = source_quote if quote_provided else existing_node.source_quote
            staged_verified = quote_ok if quote_provided else existing_node.quote_verified
            staged_note = quote_note if quote_provided else existing_node.verification_note

            if existing_node.state == "Missing" and not (
                quote_provided and quote_ok
            ):
                warnings.append(
                    f"[MISSING_REQUIREMENT_UPDATE_IGNORED] {target_id}: update lacks "
                    "verified new client evidence; Missing requirement and original quote are preserved."
                )
                diff_lines.append(
                    ScopeDiffLine(
                        requirement_id=target_id,
                        title=existing_node.title,
                        change_type="unchanged",
                        previous_text=existing_node.description,
                        proposed_text=existing_node.description,
                        previous_state=existing_node.state,
                        proposed_state=existing_node.state,
                        source_quote=existing_node.source_quote,
                        quote_verified=existing_node.quote_verified,
                        downstream_impact=[],
                        change_reason="Missing requirement preserved; no verified new client evidence.",
                    )
                )
                continue

            if existing_node.state == "Missing":
                staged_state = "Unclear"
                staged = existing_node.model_copy(
                    update={
                        "description": proposed_desc,
                        "source_quote": staged_quote,
                        "source_input_id": input_id,
                        "quote_verified": staged_verified,
                        "review_flagged": False,
                        "verification_note": staged_note,
                        "state": staged_state,
                    }
                )
                changed_fields: list[str] = []
                if _normalize_content(proposed_desc) != _normalize_content(
                    existing_node.description
                ):
                    changed_fields.append("description")
                if _normalize_content(staged_quote) != _normalize_content(
                    existing_node.source_quote
                ):
                    changed_fields.append("source quote")
                if staged_verified != existing_node.quote_verified:
                    changed_fields.append("quote verification")
                if not changed_fields:
                    diff_lines.append(
                        ScopeDiffLine(
                            requirement_id=target_id,
                            title=existing_node.title,
                            change_type="unchanged",
                            previous_text=existing_node.description,
                            proposed_text=existing_node.description,
                            previous_state=existing_node.state,
                            proposed_state=existing_node.state,
                            source_quote=existing_node.source_quote,
                            quote_verified=existing_node.quote_verified,
                            downstream_impact=[],
                            change_reason="Missing requirement preserved; no meaningful change.",
                        )
                    )
                    continue
                reason = (
                    "Verified new client evidence updates a previously Missing "
                    f"requirement; human approval required. Changed: {', '.join(changed_fields)}."
                )
            else:
                staged_state = (
                    "Confirmed"
                    if (quote_provided and quote_ok)
                    else ("Unclear" if quote_provided else existing_node.state)
                )
                staged = existing_node.model_copy(
                    update={
                        "description": proposed_desc,
                        "source_quote": staged_quote,
                        "source_input_id": (
                            input_id if quote_provided else existing_node.source_input_id
                        ),
                        "quote_verified": staged_verified,
                        "review_flagged": (
                            not staged_verified if quote_provided else existing_node.review_flagged
                        ),
                        "verification_note": staged_note,
                        "state": staged_state,
                    }
                )
                changed_fields = []
                if _normalize_content(proposed_desc) != _normalize_content(
                    existing_node.description
                ):
                    changed_fields.append("description")
                if _normalize_content(staged_quote) != _normalize_content(
                    existing_node.source_quote
                ):
                    changed_fields.append("source quote")
                if staged_verified != existing_node.quote_verified:
                    changed_fields.append("quote verification")
                if not changed_fields:
                    diff_lines.append(
                        ScopeDiffLine(
                            requirement_id=target_id,
                            title=existing_node.title,
                            change_type="unchanged",
                            previous_text=existing_node.description,
                            proposed_text=existing_node.description,
                            previous_state=existing_node.state,
                            proposed_state=existing_node.state,
                            source_quote=existing_node.source_quote,
                            quote_verified=existing_node.quote_verified,
                            downstream_impact=[],
                            change_reason="Re-extracted content matches existing requirement.",
                        )
                    )
                    continue
                reason = (
                    "Client reply changes corresponding fields: "
                    + ", ".join(changed_fields)
                    + "."
                )

            proposed_reqs = [
                staged if r.requirement_id == target_id else r for r in proposed_reqs
            ]
            evidence_quote = staged_quote if (quote_provided and quote_ok) else ""
            evidence_target, evidence_added = append_verified_quote(
                existing_node, evidence_quote, quote_provided and quote_ok
            )
            if evidence_added:
                current_reqs[idx] = evidence_target
                proposed_reqs = [
                    r.model_copy(
                        update={"additional_evidence": evidence_target.additional_evidence}
                    )
                    if r.requirement_id == target_id
                    else r
                    for r in proposed_reqs
                ]
            diff_lines.append(
                ScopeDiffLine(
                    requirement_id=target_id,
                    title=existing_node.title,
                    change_type="modified",
                    previous_text=existing_node.description,
                    proposed_text=proposed_desc,
                    previous_state=existing_node.state,
                    proposed_state=staged.state,
                    source_quote=staged_quote,
                    quote_verified=staged_verified,
                    downstream_impact=downstream,
                    change_reason=reason,
                )
            )

    # Append unchanged lines for complete Scope Diff visibility
    for r in current_reqs:
        if r.requirement_id not in touched_ids:
            diff_lines.append(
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
        "added": sum(1 for l in diff_lines if l.change_type == "added"),
        "modified": sum(1 for l in diff_lines if l.change_type == "modified"),
        "removed": sum(1 for l in diff_lines if l.change_type == "removed"),
        "conflicting": sum(1 for l in diff_lines if l.change_type == "conflicting"),
        "unchanged": sum(1 for l in diff_lines if l.change_type == "unchanged"),
    }

    diff_proposal = ScopeDiffProposal(
        diff_id=f"DIFF-{ctx.version + 1:02d}",
        base_version=ctx.version,
        proposed_version=ctx.version + 1,
        source_input_id=input_id,
        workflow_stage="InReview" if new_conflicts else "DiffGenerated",
        lines=diff_lines,
        summary=summary,
        proposed_requirements=proposed_reqs,
    )

    updated_ctx = ctx.model_copy(
        update={
            "updated_at": now,
            "raw_inputs": [*ctx.raw_inputs, reply_input],
            "requirements": current_reqs,
            "conflicts": [*ctx.conflicts, *new_conflicts],
            "pending_diff": diff_proposal,
            "activity_log": [
                *ctx.activity_log,
                ActivityEntry(
                    activity_id=f"ACT-{len(ctx.activity_log) + 1:03d}",
                    module="M4 Interactive Update",
                    summary=(
                        f"Reconciled reply {input_id}: {summary['added']} added, {summary['modified']} modified, "
                        f"{summary['removed']} removed, {len(new_conflicts)} conflict card(s) held."
                    ),
                    actor=f"{provider} + Conflict Guard",
                ),
            ],
        }
    )

    return ReconcileResponse(
        project_context=updated_ctx,
        conflicts_created=new_conflicts,
        proposed_changes_count=summary["added"] + summary["modified"] + summary["removed"] + summary["conflicting"],
        reply_quote_warnings=warnings,
    )
