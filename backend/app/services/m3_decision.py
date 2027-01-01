from __future__ import annotations

from typing import Any
from app.core.exceptions import BriefReadyError, ValidationConflictError
from app.llm.gemini_client import LLMClientProtocol
from app.models.schemas import (
    ActivityEntry,
    DecisionComparison,
    DecisionRecord,
    InterpretationRecord,
    ReadingsRequest,
    ReadingsResponse,
    RequirementRevision,
    utc_now_iso,
)
from app.services.graph_engine import compute_priority_metrics
from app.services.m2_readings import (
    evaluate_alternatives_deterministic,
    generate_interpretation_for_requirement,
)
from app.services.m5_diff_gate import rebase_pending_diff
from app.services.metrics import build_snapshot, compute_assumption_meter, compute_bqs


async def run_readings_and_decision(
    req: ReadingsRequest,
    llm: LLMClientProtocol,
) -> ReadingsResponse:
    """Orchestrate Module 2 (Two Readings + Graph Scope) and Module 3 (Decision Support)."""
    ctx = req.project_context
    target_req = next((r for r in ctx.requirements if r.requirement_id == req.requirement_id), None)
    if target_req is None:
        raise BriefReadyError(
            code="REQUIREMENT_NOT_FOUND",
            message=f"Requirement '{req.requirement_id}' does not exist in project context.",
            status_code=404,
        )

    existing_interp = next(
        (i for i in ctx.interpretations if i.requirement_id == req.requirement_id),
        None,
    )
    raw_a: dict[str, Any] | None = None
    raw_b: dict[str, Any] | None = None
    adv_rec: str | None = None
    adv_rat: str | None = None

    if req.action == "generate" or existing_interp is None:
        interp, raw_a, raw_b, adv_rec, adv_rat = await generate_interpretation_for_requirement(
            ctx, target_req, llm
        )
    else:
        # Always recompute deterministic ScopeStrip & P = 0.6B + 0.4D on current graph
        opt_a, opt_b, strip = compute_priority_metrics(
            target_req.requirement_id,
            existing_interp.reading_a,
            existing_interp.reading_b,
            ctx.requirements,
        )
        interp = existing_interp.model_copy(
            update={"reading_a": opt_a, "reading_b": opt_b, "scope_strip": strip}
        )

    existing_comp = next((c for c in ctx.comparisons if c.requirement_id == req.requirement_id), None)
    if raw_a is None and existing_comp is not None:
        # Preserve qualitative explanations/scores if re-evaluating weights without regenerating LLM call
        for alt in existing_comp.alternatives:
            if alt.option_key == "Reading A":
                raw_a = {
                    "scores": alt.scores,
                    "trade_off_explanation": alt.trade_off_explanation,
                    "risks": alt.risks,
                    "benefits": alt.benefits,
                }
            elif alt.option_key == "Reading B":
                raw_b = {
                    "scores": alt.scores,
                    "trade_off_explanation": alt.trade_off_explanation,
                    "risks": alt.risks,
                    "benefits": alt.benefits,
                }
        adv_rec = existing_comp.advisory_recommendation
        adv_rat = existing_comp.advisory_rationale

    comparison: DecisionComparison = evaluate_alternatives_deterministic(
        interp, raw_a, raw_b, req.weights, adv_rec, adv_rat
    )

    new_interps = [i for i in ctx.interpretations if i.requirement_id != req.requirement_id]
    new_interps.append(interp)

    new_comps = [c for c in ctx.comparisons if c.requirement_id != req.requirement_id]
    new_comps.append(comparison)

    now = utc_now_iso()
    new_reqs = list(ctx.requirements)
    new_decisions = list(ctx.decisions)
    new_activities = list(ctx.activity_log)
    new_snapshots = list(ctx.snapshots)
    new_version = ctx.version

    if req.action == "decide":
        if req.human_decision is None:
            raise BriefReadyError(
                code="HUMAN_DECISION_REQUIRED",
                message="human_decision payload is required when action='decide'.",
                status_code=422,
            )
        has_open_conflict = target_req.state == "Conflict" or any(
            c.status == "Open" and req.requirement_id in c.affected_requirement_ids
            for c in ctx.conflicts
        )
        if has_open_conflict:
            raise ValidationConflictError(
                message=(
                    f"Requirement {req.requirement_id} has an open Conflict Card. "
                    "Resolve the conflict via Scope Diff & Approval Gate before updating its decision."
                ),
                code="OPEN_CONFLICT_BLOCKS_DECISION",
            )

        hd = req.human_decision
        if hd.selected_option == "Pending":
            raise BriefReadyError(
                code="INVALID_DECISION_OPTION",
                message="Cannot record 'Pending' as a human decision.",
                status_code=422,
            )
        if hd.selected_option == "Custom" and not (hd.custom_explanation or "").strip():
            raise BriefReadyError(
                code="CUSTOM_EXPLANATION_REQUIRED",
                message="Provide an explanation when selecting 'Other / Explain'.",
                status_code=422,
            )

        new_version = ctx.version + 1
        interp = interp.model_copy(
            update={
                "review_status": hd.selected_option,
                "custom_explanation": hd.custom_explanation,
                "selected_at": now,
                "decision_context_version": new_version,
            }
        )
        new_interps = [i for i in new_interps if i.requirement_id != req.requirement_id]
        new_interps.append(interp)

        # Determine human-approved update to requirement node
        updated_req = target_req
        if hd.selected_option == "Unsure":
            updated_req = target_req.model_copy(
                update={
                    "state": "Unclear",
                    "approval_status": "NeedsClarification",
                }
            )
            chosen_label = "Unsure / Request Clarification"
        else:
            if hd.selected_option == "SelectedA":
                chosen_summary = f"{interp.reading_a.interpretation_title}: {interp.reading_a.summary or '; '.join(interp.reading_a.implied_functionality[:3])}"
                chosen_label = f"Reading A ({interp.reading_a.interpretation_title})"
                scr, tbl = interp.scope_strip.reading_a_screens, interp.scope_strip.reading_a_tables
            elif hd.selected_option == "SelectedB":
                chosen_summary = f"{interp.reading_b.interpretation_title}: {interp.reading_b.summary or '; '.join(interp.reading_b.implied_functionality[:3])}"
                chosen_label = f"Reading B ({interp.reading_b.interpretation_title})"
                scr, tbl = interp.scope_strip.reading_b_screens, interp.scope_strip.reading_b_tables
            elif hd.selected_option == "SelectedBoth":
                chosen_summary = f"Both readings supported ({interp.reading_a.interpretation_title} + {interp.reading_b.interpretation_title})"
                chosen_label = "Select Both (A + B)"
                scr = max(interp.scope_strip.reading_a_screens, interp.scope_strip.reading_b_screens) + 1
                tbl = max(interp.scope_strip.reading_a_tables, interp.scope_strip.reading_b_tables)
            else:  # Custom
                chosen_summary = str(hd.custom_explanation).strip()
                chosen_label = f"Custom: {chosen_summary}"
                scr, tbl = target_req.implied_screens, target_req.implied_tables

            next_req_ver = target_req.version + 1
            rev = RequirementRevision(
                version=next_req_ver,
                title=target_req.title,
                description=f"{target_req.description} — Approved choice: {chosen_summary}",
                state="Confirmed",
                approval_status="Approved",
                source_quote=target_req.source_quote,
                quote_verified=target_req.quote_verified,
                changed_at=now,
                change_reason=f"Human decision ({chosen_label}) by {hd.owner}",
            )
            updated_req = target_req.model_copy(
                update={
                    "description": rev.description,
                    "state": "Confirmed",
                    "approval_status": "Approved",
                    "implied_screens": scr,
                    "implied_tables": tbl,
                    "version": next_req_ver,
                    "history": [*target_req.history, rev],
                }
            )

        last_requirement_decision = next(
            (d for d in reversed(new_decisions) if d.requirement_id == req.requirement_id),
            None,
        )
        if (
            last_requirement_decision is not None
            and last_requirement_decision.selected_option == chosen_label
            and last_requirement_decision.rationale == hd.rationale
            and last_requirement_decision.owner == hd.owner
        ):
            raise ValidationConflictError(
                message=(
                    f"Duplicate decision submission prevented for {req.requirement_id}: "
                    f"'{chosen_label}' was already recorded with the same rationale and owner. "
                    "Change the option or rationale to record a new decision."
                ),
                code="DUPLICATE_DECISION",
                details={
                    "requirement_id": req.requirement_id,
                    "selected_option": chosen_label,
                    "existing_decision_id": last_requirement_decision.decision_id,
                },
            )

        new_reqs = [updated_req if r.requirement_id == req.requirement_id else r for r in new_reqs]
        dec_rec = DecisionRecord(
            decision_id=f"DEC-{len(new_decisions) + 1:03d}",
            requirement_id=req.requirement_id,
            interpretation_id=interp.interpretation_id,
            alternatives=[a.option_key for a in comparison.alternatives] + ["Other", "Unsure"],
            evaluation_results=comparison.alternatives,
            selected_option=chosen_label,
            rationale=hd.rationale,
            owner=hd.owner,
            timestamp=now,
            priority_score=comparison.priority_score,
            context_version=new_version,
        )
        new_decisions.append(dec_rec)
        new_activities.append(
            ActivityEntry(
                activity_id=f"ACT-{len(new_activities) + 1:03d}",
                module="M3 Decision Support",
                summary=f"{req.requirement_id} decided as '{chosen_label}' (P={comparison.priority_score:.2f}).",
                actor=hd.owner,
            )
        )
    else:
        new_activities.append(
            ActivityEntry(
                activity_id=f"ACT-{len(new_activities) + 1:03d}",
                module="M2 Two Readings",
                summary=f"Generated/evaluated Two Readings for {req.requirement_id} (P={comparison.priority_score:.2f}).",
                actor=f"{getattr(llm, 'provider_name', 'AI')} + Graph Calculator",
            )
        )

    updated_ctx = ctx.model_copy(
        update={
            "version": new_version,
            "updated_at": now,
            "requirements": new_reqs,
            "interpretations": new_interps,
            "decisions": new_decisions,
            "comparisons": new_comps,
            "activity_log": new_activities,
        }
    )

    if req.action == "decide":
        if updated_ctx.pending_diff is not None:
            updated_ctx = updated_ctx.model_copy(
                update={
                    "pending_diff": rebase_pending_diff(
                        updated_ctx.pending_diff,
                        updated_ctx.requirements,
                        new_version,
                    )
                }
            )
        snap = build_snapshot(
            updated_ctx,
            trigger_action="M3_HUMAN_DECISION",
            summary=f"Decision recorded for {req.requirement_id} by {req.human_decision.owner}.",  # type: ignore[union-attr]
        )
        updated_ctx = updated_ctx.model_copy(update={"snapshots": [*new_snapshots, snap]})

    return ReadingsResponse(
        project_context=updated_ctx,
        interpretation=interp,
        decision_evaluation=comparison,
        bqs=compute_bqs(updated_ctx),
        assumption_meter=compute_assumption_meter(updated_ctx),
    )
