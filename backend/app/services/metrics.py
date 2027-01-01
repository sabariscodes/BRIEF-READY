from __future__ import annotations

from datetime import datetime

from app.models.schemas import (
    AssumptionMeter,
    BQSBreakdown,
    BQSComponent,
    RequirementNode,
    SharedProjectContext,
    VersionSnapshot,
)
from app.services.graph_engine import get_downstream_dependents


def _unique_requirements(requirements: list[RequirementNode]) -> list[RequirementNode]:
    """Deduplicate requirements by requirement_id (first occurrence wins)."""
    seen: set[str] = set()
    unique: list[RequirementNode] = []
    for requirement in requirements:
        if requirement.requirement_id in seen:
            continue
        seen.add(requirement.requirement_id)
        unique.append(requirement)
    return unique


def _is_valid_approval_decision(requirement: RequirementNode, open_conflict_ids: set[str]) -> bool:
    """Decision Completeness: recorded approval not invalidated by Missing/Conflict or an open conflict."""
    return (
        requirement.state not in ("Missing", "Conflict")
        and requirement.approval_status == "Approved"
        and requirement.requirement_id not in open_conflict_ids
    )


def _is_resolved_ambiguity(requirement: RequirementNode, open_conflict_ids: set[str]) -> bool:
    """Ambiguity Resolution: confirmed, approved, and not affected by an open conflict."""
    return (
        requirement.state == "Confirmed"
        and requirement.approval_status == "Approved"
        and requirement.requirement_id not in open_conflict_ids
    )


def compute_bqs(context: SharedProjectContext) -> BQSBreakdown:
    """Deterministically compute Brief Quality Score (0-100) using fixed proposal weights."""
    reqs = _unique_requirements(context.requirements)
    total = len(reqs)
    if total == 0:
        components = [
            BQSComponent(name="Requirement Coverage", weight=0.25, raw_score=0.0, weighted_points=0.0, detail="0 requirements extracted"),
            BQSComponent(name="Evidence Traceability", weight=0.25, raw_score=0.0, weighted_points=0.0, detail="0 verified quotes"),
            BQSComponent(name="Decision Completeness", weight=0.20, raw_score=0.0, weighted_points=0.0, detail="0 approved decisions"),
            BQSComponent(name="Ambiguity Resolution", weight=0.15, raw_score=0.0, weighted_points=0.0, detail="0 resolved ambiguities"),
            BQSComponent(name="Contradiction Detection", weight=0.15, raw_score=0.0, weighted_points=0.0, detail="No requirements analyzed"),
        ]
        return BQSBreakdown(total_score=0.0, components=components)

    # 1. Requirement Coverage (25%): non-Missing requirements covered
    non_missing = [r for r in reqs if r.state != "Missing"]
    coverage_raw = round((len(non_missing) / total) * 100.0, 2)

    # 2. Evidence Traceability (25%): quote_verified among non-Missing requirements
    if non_missing:
        verified_cnt = sum(1 for r in non_missing if r.quote_verified)
        trace_raw = round((verified_cnt / len(non_missing)) * 100.0, 2)
    else:
        verified_cnt = 0
        trace_raw = 0.0

    open_conflict_ids = {
        rid
        for conflict in context.conflicts
        if conflict.status == "Open"
        for rid in conflict.affected_requirement_ids
    }

    # 3. Decision Completeness (20%): valid recorded human approvals.
    # Missing/Conflict, open-conflict, Pending/Rejected/NeedsClarification items do not
    # count. Unclear + Approved does count as a recorded human approval decision.
    approved_cnt = sum(
        1 for r in reqs if _is_valid_approval_decision(r, open_conflict_ids)
    )
    decision_raw = round((approved_cnt / total) * 100.0, 2)

    # 4. Ambiguity Resolution (15%): resolved only when confirmed, approved, and not
    # affected by an Open Conflict Card. Unclear requirements remain unresolved.
    resolved_amb_cnt = sum(
        1 for r in reqs if _is_resolved_ambiguity(r, open_conflict_ids)
    )
    amb_raw = round((resolved_amb_cnt / total) * 100.0, 2)

    # 5. Contradiction Detection (15%): active unresolved conflicts penalize completeness
    open_conflicts = sum(1 for c in context.conflicts if c.status == "Open")
    conflict_reqs = sum(1 for r in reqs if r.state == "Conflict")
    unresolved_conflicts = max(open_conflicts, conflict_reqs)
    conflict_raw = round(max(0.0, (1.0 - (unresolved_conflicts / total)) * 100.0), 2)

    components = [
        BQSComponent(
            name="Requirement Coverage",
            weight=0.25,
            raw_score=coverage_raw,
            weighted_points=round(coverage_raw * 0.25, 2),
            detail=f"{len(non_missing)}/{total} non-missing requirements",
        ),
        BQSComponent(
            name="Evidence Traceability",
            weight=0.25,
            raw_score=trace_raw,
            weighted_points=round(trace_raw * 0.25, 2),
            detail=f"{verified_cnt}/{len(non_missing) or 0} verbatim quotes verified",
        ),
        BQSComponent(
            name="Decision Completeness",
            weight=0.20,
            raw_score=decision_raw,
            weighted_points=round(decision_raw * 0.20, 2),
            detail=f"{approved_cnt}/{total} requirements human-approved",
        ),
        BQSComponent(
            name="Ambiguity Resolution",
            weight=0.15,
            raw_score=amb_raw,
            weighted_points=round(amb_raw * 0.15, 2),
            detail=f"{resolved_amb_cnt}/{total} ambiguities resolved",
        ),
        BQSComponent(
            name="Contradiction Detection",
            weight=0.15,
            raw_score=conflict_raw,
            weighted_points=round(conflict_raw * 0.15, 2),
            detail=f"{unresolved_conflicts} open conflict(s) remaining",
        ),
    ]
    total_score = round(min(100.0, max(0.0, sum(c.weighted_points for c in components))), 2)
    return BQSBreakdown(total_score=total_score, components=components)


def compute_assumption_meter(context: SharedProjectContext) -> AssumptionMeter:
    """Compute blocking-impact-weighted % of project scope still 'To Be Confirmed'."""
    reqs = _unique_requirements(context.requirements)
    if not reqs:
        return AssumptionMeter(
            unconfirmed_percentage=100.0,
            confirmed_percentage=0.0,
            unresolved_count=0,
            total_count=0,
            high_blocking_unresolved=[],
        )

    open_conflict_ids = {
        rid
        for conflict in context.conflicts
        if conflict.status == "Open"
        for rid in conflict.affected_requirement_ids
    }
    total_weight = 0.0
    unconfirmed_weight = 0.0
    unresolved_items: list[tuple[int, str]] = []

    for r in reqs:
        downstream = get_downstream_dependents(r.requirement_id, reqs)
        weight = 1.0 + len(downstream)
        total_weight += weight
        is_confirmed_and_approved = (
            r.state == "Confirmed"
            and r.approval_status == "Approved"
            and r.requirement_id not in open_conflict_ids
        )
        if not is_confirmed_and_approved:
            unconfirmed_weight += weight
            unresolved_items.append((len(downstream), r.requirement_id))

    unconfirmed_pct = round((unconfirmed_weight / total_weight) * 100.0, 1) if total_weight > 0 else 100.0
    confirmed_pct = round(max(0.0, 100.0 - unconfirmed_pct), 1)
    unresolved_items.sort(key=lambda pair: (-pair[0], pair[1]))

    return AssumptionMeter(
        unconfirmed_percentage=unconfirmed_pct,
        confirmed_percentage=confirmed_pct,
        unresolved_count=len(unresolved_items),
        total_count=len(reqs),
        high_blocking_unresolved=[rid for _, rid in unresolved_items[:5]],
    )


def _snapshot_belongs_to_context(
    snapshot: VersionSnapshot, context: SharedProjectContext
) -> bool:
    if snapshot.project_id and snapshot.project_id != context.project_id:
        return False
    if not context.is_demo and snapshot.trigger_action == "SEED_DEMO_INIT":
        return False
    return True


def _snapshot_timestamp(snapshot: VersionSnapshot) -> float:
    try:
        return datetime.fromisoformat(snapshot.timestamp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return float("inf")


def select_snapshot_for_version(
    context: SharedProjectContext, version: int
) -> VersionSnapshot | None:
    """Pick the canonical historical snapshot for a version without mutating history."""
    candidates = [
        (index, snapshot)
        for index, snapshot in enumerate(context.snapshots)
        if snapshot.version == version and _snapshot_belongs_to_context(snapshot, context)
    ]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda pair: (_snapshot_timestamp(pair[1]), pair[0]),
    )[1]


def build_snapshot(
    context: SharedProjectContext,
    trigger_action: str,
    summary: str,
) -> VersionSnapshot:
    """Create an immutable historical snapshot for Decision Replay."""
    bqs = compute_bqs(context)
    meter = compute_assumption_meter(context)
    return VersionSnapshot(
        snapshot_id=f"SNAP-{context.project_id}-v{context.version}",
        project_id=context.project_id,
        version=context.version,
        trigger_action=trigger_action,
        summary=summary,
        requirements=[r.model_copy(deep=True) for r in context.requirements],
        interpretations=[i.model_copy(deep=True) for i in context.interpretations],
        decisions=[d.model_copy(deep=True) for d in context.decisions],
        conflicts=[c.model_copy(deep=True) for c in context.conflicts],
        bqs_score=bqs.total_score,
        assumption_unconfirmed_pct=meter.unconfirmed_percentage,
        activity_log=[a.model_copy(deep=True) for a in context.activity_log],
        brief_overrides=dict(context.brief_overrides),
    )
