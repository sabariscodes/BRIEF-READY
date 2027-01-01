from __future__ import annotations

from app.models.schemas import (
    ConflictCard,
    ConflictResolutionInput,
    DecisionRecord,
    DiffRequest,
    GateDecisionInput,
    RawClientInput,
    RequirementNode,
    RequirementRevision,
    SharedProjectContext,
    VersionSnapshot,
)
from app.services.m5_diff_gate import run_m5_diff_gate


def _clarification_context() -> SharedProjectContext:
    rev07 = RequirementRevision(
        version=2,
        title="Add Items to Cart",
        description="Customers can add products to a shopping cart.",
        state="Confirmed",
        approval_status="Approved",
        source_quote="add products to a shopping cart",
        quote_verified=True,
        change_reason="Previously approved cart behavior",
    )
    req07 = RequirementNode(
        requirement_id="REQ-07",
        title="Add Items to Cart",
        description="Customers can add products to a shopping cart.",
        source_quote="add products to a shopping cart",
        quote_verified=True,
        state="Conflict",
        approval_status="Approved",
        version=2,
        history=[rev07],
    )
    req08 = RequirementNode(
        requirement_id="REQ-08",
        title="Place Orders",
        description="Customers place orders for items selected during checkout.",
        source_quote="place orders",
        quote_verified=True,
        state="Confirmed",
        approval_status="Approved",
        depends_on=["REQ-07"],
        version=1,
    )
    req09 = RequirementNode(
        requirement_id="REQ-09",
        title="Product Catalog",
        description="Customers browse the product catalog.",
        source_quote="browse the product catalog",
        quote_verified=True,
        state="Confirmed",
        approval_status="Approved",
        version=1,
    )
    rev10 = RequirementRevision(
        version=1,
        title="Product Reviews",
        description="Customers can review products.",
        state="Confirmed",
        approval_status="Approved",
        source_quote="product reviews",
        quote_verified=True,
        change_reason="Previously approved reviews",
    )
    req10 = RequirementNode(
        requirement_id="REQ-10",
        title="Product Reviews",
        description="Customers can review products.",
        source_quote="product reviews",
        quote_verified=True,
        state="Conflict",
        approval_status="Approved",
        version=1,
        history=[rev10],
    )
    old_decision = DecisionRecord(
        decision_id="DEC-001",
        requirement_id="REQ-08",
        alternatives=["Reading A", "Reading B"],
        evaluation_results=[],
        selected_option="Reading A (Standard Order Placement)",
        rationale="Existing human decision must be preserved.",
        owner="Original Reviewer",
        timestamp="2026-01-01T00:00:00+00:00",
        priority_score=0.4,
        context_version=1,
    )
    legacy_snapshot = VersionSnapshot(
        version=1,
        trigger_action="M3_HUMAN_DECISION",
        summary="Original human approval snapshot",
        requirements=[req07.model_copy(deep=True), req08.model_copy(deep=True), req09.model_copy(deep=True)],
        interpretations=[],
        decisions=[old_decision.model_copy(deep=True)],
        conflicts=[],
        bqs_score=82.0,
        assumption_unconfirmed_pct=10.0,
    )
    return SharedProjectContext(
        project_id="p-clarification-consistency",
        name="E-Commerce Integrity Test",
        version=2,
        raw_inputs=[
            RawClientInput(
                input_id="IN-01",
                text="add products to a shopping cart; place orders; browse the product catalog",
            )
        ],
        requirements=[req07, req08, req09, req10],
        decisions=[old_decision],
        conflicts=[
            ConflictCard(
                conflict_id="CONF-01",
                affected_requirement_ids=["REQ-07", "REQ-08"],
                original_approved_statement="Customers can add products to a shopping cart.",
                new_client_statement="Remove cart storage before checkout.",
                new_input_id="IN-02",
                new_quote_verified=True,
                conflict_explanation="Contradicts previously approved cart behavior.",
                downstream_impact=["REQ-08"],
                current_version=2,
                previous_state="Confirmed",
                proposed_resolution="Clarify whether cart is removed or retained.",
                status="Open",
            ),
            ConflictCard(
                conflict_id="CONF-02",
                affected_requirement_ids=["REQ-10"],
                original_approved_statement="Customers can review products.",
                new_client_statement="Remove product reviews.",
                new_input_id="IN-02",
                new_quote_verified=True,
                conflict_explanation="Contradicts previously approved reviews.",
                downstream_impact=[],
                current_version=1,
                previous_state="Confirmed",
                proposed_resolution="Keep or remove product reviews.",
                status="Open",
            ),
        ],
        snapshots=[legacy_snapshot],
    )


def _gate_request(
    ctx: SharedProjectContext, action: str
) -> DiffRequest:
    return DiffRequest(
        project_context=ctx,
        action="apply_gate",
        gate_decision=GateDecisionInput(
            action=action,  # type: ignore[arg-type]
            conflict_resolutions=[
                ConflictResolutionInput(
                    conflict_id="CONF-01",
                    resolution="RequestClarification",
                    rationale="Need client answer on cart behavior.",
                    owner="Reviewer",
                )
            ],
            approved_req_ids=[],
            rejected_req_ids=[],
            reviewer="Reviewer",
            note="Clarify CONF-01 before merging.",
        ),
    )


def _status_vector(ctx: SharedProjectContext) -> list[tuple[str, str, str]]:
    return sorted(
        (r.requirement_id, r.state, r.approval_status)
        for r in ctx.requirements
    )


def test_both_request_clarification_paths_produce_identical_status_changes() -> None:
    ctx = _clarification_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_decision_dump = ctx.decisions[0].model_dump()
    original_reqs = {r.requirement_id: r.model_dump() for r in ctx.requirements}

    gate_action = run_m5_diff_gate(_gate_request(ctx, "RequestClarification"))
    approve_resolution = run_m5_diff_gate(_gate_request(ctx, "ApproveMerge"))

    ctx_a = gate_action.project_context
    ctx_b = approve_resolution.project_context

    assert _status_vector(ctx_a) == _status_vector(ctx_b)
    reqs_a = {r.requirement_id: r for r in ctx_a.requirements}
    reqs_b = {r.requirement_id: r for r in ctx_b.requirements}

    assert reqs_a["REQ-07"].state == "Unclear"
    assert reqs_a["REQ-07"].approval_status == "NeedsClarification"
    assert reqs_b["REQ-07"].state == "Unclear"
    assert reqs_b["REQ-07"].approval_status == "NeedsClarification"

    assert reqs_a["REQ-08"].state == "Confirmed"
    assert reqs_a["REQ-08"].approval_status == "NeedsClarification"
    assert reqs_b["REQ-08"].state == "Confirmed"
    assert reqs_b["REQ-08"].approval_status == "NeedsClarification"
    assert reqs_a["REQ-08"].depends_on == ["REQ-07"]
    assert reqs_b["REQ-08"].depends_on == ["REQ-07"]

    for rid in ("REQ-07", "REQ-08", "REQ-09", "REQ-10"):
        for ctx_side in (reqs_a, reqs_b):
            assert ctx_side[rid].description == original_reqs[rid]["description"]
            assert ctx_side[rid].source_quote == original_reqs[rid]["source_quote"]
            assert ctx_side[rid].requirement_id == original_reqs[rid]["requirement_id"]
            assert ctx_side[rid].depends_on == original_reqs[rid]["depends_on"]

    assert reqs_a["REQ-09"].state == "Confirmed"
    assert reqs_a["REQ-09"].approval_status == "Approved"
    assert reqs_b["REQ-09"].state == "Confirmed"
    assert reqs_b["REQ-09"].approval_status == "Approved"
    assert reqs_a["REQ-10"].state == "Conflict"
    assert reqs_a["REQ-10"].approval_status == "Approved"
    assert reqs_b["REQ-10"].state == "Conflict"
    assert reqs_b["REQ-10"].approval_status == "Approved"

    for ctx_side in (ctx_a, ctx_b):
        cards = {c.conflict_id: c for c in ctx_side.conflicts}
        assert cards["CONF-01"].status == "Resolved"
        assert cards["CONF-01"].resolution_choice == "RequestClarification"
        assert cards["CONF-01"].resolved_by == "Reviewer"
        assert cards["CONF-01"].affected_requirement_ids == ["REQ-07", "REQ-08"]
        assert cards["CONF-01"].downstream_impact == ["REQ-08"]
        assert cards["CONF-01"].original_approved_statement == "Customers can add products to a shopping cart."
        assert cards["CONF-02"].status == "Open"

        conflict_decisions = [d for d in ctx_side.decisions if d.conflict_id == "CONF-01"]
        assert len(conflict_decisions) == 1
        decision = conflict_decisions[0]
        assert decision.requirement_id == "REQ-07"
        assert decision.resolution_choice == "RequestClarification"
        assert decision.owner == "Reviewer"
        assert decision.rationale
        assert "CONF-01" in decision.rationale
        assert decision.downstream_impact == ["REQ-08"]

        assert ctx_side.decisions[0].model_dump() == old_decision_dump
        assert ctx_side.snapshots[0].model_dump() == old_snapshot_dump
        assert len(ctx_side.snapshots) == 2
        new_snapshot = ctx_side.snapshots[-1]
        assert new_snapshot.version == ctx.version + 1
        snapshot_reqs = {r.requirement_id: r for r in new_snapshot.requirements}
        assert snapshot_reqs["REQ-07"].state == "Unclear"
        assert snapshot_reqs["REQ-07"].approval_status == "NeedsClarification"
        assert snapshot_reqs["REQ-08"].state == "Confirmed"
        assert snapshot_reqs["REQ-08"].approval_status == "NeedsClarification"
        assert any(d.conflict_id == "CONF-01" for d in new_snapshot.decisions)

    assert ctx_a.version == ctx.version + 1
    assert ctx_b.version == ctx.version + 1


def test_other_conflict_resolution_remains_unaffected() -> None:
    ctx = _clarification_context()
    response = run_m5_diff_gate(
        DiffRequest(
            project_context=ctx,
            action="apply_gate",
            gate_decision=GateDecisionInput(
                action="ApproveMerge",
                conflict_resolutions=[
                    ConflictResolutionInput(
                        conflict_id="CONF-02",
                        resolution="KeepApproved",
                        rationale="Keep existing product reviews.",
                        owner="Reviewer",
                    )
                ],
                approved_req_ids=[],
                rejected_req_ids=[],
                reviewer="Reviewer",
            ),
        )
    )
    reqs = {r.requirement_id: r for r in response.project_context.requirements}
    assert reqs["REQ-10"].state == "Confirmed"
    assert reqs["REQ-10"].approval_status == "Approved"
    assert reqs["REQ-07"].state == "Conflict"
    assert reqs["REQ-07"].approval_status == "Approved"
    assert reqs["REQ-08"].state == "Confirmed"
    assert reqs["REQ-08"].approval_status == "Approved"
    assert reqs["REQ-09"].state == "Confirmed"
    assert reqs["REQ-09"].approval_status == "Approved"
    cards = {c.conflict_id: c for c in response.project_context.conflicts}
    assert cards["CONF-01"].status == "Open"
    assert cards["CONF-02"].status == "Resolved"
    assert cards["CONF-02"].resolution_choice == "KeepApproved"
