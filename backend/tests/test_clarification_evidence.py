from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.main import create_app
from app.models.schemas import (
    ConflictCard,
    DecisionRecord,
    DiffRequest,
    GateDecisionInput,
    RawClientInput,
    ReconcileRequest,
    RequirementNode,
    ScopeDiffLine,
    ScopeDiffProposal,
    SharedProjectContext,
    VersionSnapshot,
)
from app.services.m4_reconcile import run_m4_reconcile
from app.services.m5_diff_gate import run_m5_diff_gate


FOLLOWUP_QUOTE = (
    "The website must allow customers to register, sign in, and manage their accounts, "
    "including guest checkout."
)
RETENTION_QUOTE = "The system must define how long customer and order data is retained."
CLOUD_QUOTE = "The website must support deployment on a cloud hosting platform."


def _req(
    requirement_id: str,
    title: str,
    description: str,
    source_quote: str,
    *,
    state: str = "Unclear",
    approval_status: str = "Pending",
    quote_verified: bool = True,
    category: str = "constraint",
    additional_evidence: list[str] | None = None,
) -> RequirementNode:
    return RequirementNode(
        requirement_id=requirement_id,
        title=title,
        description=description,
        category=category,  # type: ignore[arg-type]
        source_quote=source_quote,
        source_input_id="IN-01",
        state=state,  # type: ignore[arg-type]
        approval_status=approval_status,  # type: ignore[arg-type]
        quote_verified=quote_verified,
        review_flagged=not quote_verified,
        additional_evidence=additional_evidence or [],
    )


class StubLLM:
    provider_name = "Gemini"

    def __init__(self, changes: list[dict[str, Any]]) -> None:
        self.changes = changes

    async def reconcile_reply(
        self, reply_text: str, existing_requirements: list[RequirementNode]
    ) -> dict[str, Any]:
        return {"changes": self.changes}


def _clarification_context() -> SharedProjectContext:
    req08 = _req(
        "REQ-08",
        "Guest vs Account Checkout Rules",
        "Guest checkout and account rules are omitted.",
        "",
        state="Missing",
        approval_status="Pending",
        quote_verified=False,
        category="role",
    )
    req13 = _req(
        "REQ-13",
        "Data Retention Policy",
        "Define how long customer and order data is retained.",
        RETENTION_QUOTE,
        state="Unclear",
        approval_status="Pending",
    )
    req15 = _req(
        "REQ-15",
        "Cloud Hosting Platform Deployment",
        "The website must support deployment on a cloud hosting platform.",
        CLOUD_QUOTE,
        state="Unclear",
        approval_status="Pending",
    )
    old_decision = DecisionRecord(
        decision_id="DEC-001",
        requirement_id="REQ-08",
        alternatives=["Reading A", "Reading B"],
        evaluation_results=[],
        selected_option="Reading A (Guest Checkout Rules)",
        rationale="Preserve original account scope.",
        owner="Reviewer",
        timestamp="2026-01-01T00:00:00+00:00",
        priority_score=0.5,
        context_version=1,
    )
    snapshot = VersionSnapshot(
        version=1,
        trigger_action="M1_ANALYZE",
        summary="Historical baseline snapshot",
        requirements=[
            req08.model_copy(deep=True),
            req13.model_copy(deep=True),
            req15.model_copy(deep=True),
        ],
        interpretations=[],
        decisions=[old_decision.model_copy(deep=True)],
        conflicts=[],
        bqs_score=70.0,
        assumption_unconfirmed_pct=30.0,
    )
    staged08 = req08.model_copy(
        update={
            "description": "Customers can register, sign in, and manage accounts, including guest checkout.",
            "source_quote": FOLLOWUP_QUOTE,
            "quote_verified": True,
            "state": "Unclear",
        }
    )
    diff = ScopeDiffProposal(
        diff_id="DIFF-02",
        base_version=1,
        proposed_version=2,
        source_input_id="IN-02",
        workflow_stage="DiffGenerated",
        lines=[
            ScopeDiffLine(
                requirement_id="REQ-08",
                title=req08.title,
                change_type="modified",
                previous_text=req08.description,
                proposed_text="Customers can register, sign in, and manage accounts, including guest checkout.",
                previous_state="Missing",
                proposed_state="Unclear",
                source_quote=FOLLOWUP_QUOTE,
                quote_verified=True,
                downstream_impact=[],
                change_reason="Verified new client evidence updates a previously Missing requirement; human approval required.",
            ),
            ScopeDiffLine(
                requirement_id="REQ-13",
                title=req13.title,
                change_type="added",
                previous_text=None,
                proposed_text=req13.description,
                previous_state=None,
                proposed_state="Unclear",
                source_quote=RETENTION_QUOTE,
                quote_verified=True,
                downstream_impact=[],
                change_reason="New requirement from client reply IN-02.",
            ),
            ScopeDiffLine(
                requirement_id="REQ-15",
                title=req15.title,
                change_type="added",
                previous_text=None,
                proposed_text=req15.description,
                previous_state=None,
                proposed_state="Unclear",
                source_quote=CLOUD_QUOTE,
                quote_verified=True,
                downstream_impact=[],
                change_reason="New requirement from client reply IN-02.",
            ),
        ],
        summary={"added": 2, "modified": 1, "removed": 0, "conflicting": 0, "unchanged": 0},
        proposed_requirements=[staged08, req13.model_copy(deep=True), req15.model_copy(deep=True)],
    )
    return SharedProjectContext(
        project_id="p-clarification-evidence",
        name="Duplicate Detection Test 4 - Retest",
        version=1,
        raw_inputs=[
            RawClientInput(input_id="IN-01", text="Initial requirements."),
            RawClientInput(input_id="IN-02", text=f"{FOLLOWUP_QUOTE} {RETENTION_QUOTE} {CLOUD_QUOTE}"),
        ],
        requirements=[req08, req13, req15],
        decisions=[old_decision],
        snapshots=[snapshot],
        pending_diff=diff,
    )


def test_request_clarification_attaches_verified_followup_evidence_to_missing_req08() -> None:
    ctx = _clarification_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_decision_dump = ctx.decisions[0].model_dump()
    old_req08 = next(r for r in ctx.requirements if r.requirement_id == "REQ-08")
    old_req13 = next(r for r in ctx.requirements if r.requirement_id == "REQ-13")
    old_req15 = next(r for r in ctx.requirements if r.requirement_id == "REQ-15")
    old_pending_lines = {
        l.requirement_id: l.model_dump() for l in ctx.pending_diff.lines  # type: ignore[union-attr]
    }
    old_proposed = {
        r.requirement_id: r.model_dump() for r in ctx.pending_diff.proposed_requirements  # type: ignore[union-attr]
    }

    resp = run_m5_diff_gate(
        DiffRequest(
            project_context=ctx,
            action="apply_gate",
            gate_decision=GateDecisionInput(
                action="RequestClarification",
                conflict_resolutions=[],
                approved_req_ids=["REQ-08", "REQ-13", "REQ-15"],
                rejected_req_ids=[],
                reviewer="Reviewer",
                note="Clarify account registration scope.",
            ),
        )
    )

    updated = resp.project_context
    reqs = {r.requirement_id: r for r in updated.requirements}
    req08 = reqs["REQ-08"]
    assert req08.requirement_id == "REQ-08"
    assert req08.title == old_req08.title
    assert req08.description == old_req08.description
    assert req08.source_quote == ""
    assert req08.state == "Missing"
    assert req08.approval_status == "NeedsClarification"
    assert req08.quote_verified is False
    assert req08.additional_evidence == [FOLLOWUP_QUOTE]
    assert req08.version == old_req08.version
    assert req08.history == old_req08.history

    # Account registration/sign-in and guest checkout both remain represented in evidence.
    assert "register, sign in" in req08.additional_evidence[0]
    assert "guest checkout" in req08.additional_evidence[0]

    # Added staged requirements are not altered by clarification on REQ-08.
    assert reqs["REQ-13"].model_dump() == old_req13.model_dump()
    assert reqs["REQ-15"].model_dump() == old_req15.model_dump()
    assert reqs["REQ-13"].additional_evidence == []
    assert reqs["REQ-15"].additional_evidence == []

    pending = updated.pending_diff
    assert pending is not None
    assert pending.workflow_stage == "ClarificationRequested"
    pending_by_id = {l.requirement_id: l for l in pending.lines}
    assert pending_by_id["REQ-08"].change_type == "modified"
    assert pending_by_id["REQ-08"].source_quote == FOLLOWUP_QUOTE
    assert pending_by_id["REQ-08"].quote_verified is True
    for rid in ("REQ-13", "REQ-15"):
        assert pending_by_id[rid].model_dump() == old_pending_lines[rid]
    for rid in ("REQ-13", "REQ-15"):
        proposed = next(r for r in pending.proposed_requirements if r.requirement_id == rid)
        assert proposed.model_dump() == old_proposed[rid]

    assert updated.snapshots == ctx.snapshots
    assert [s.model_dump() for s in updated.snapshots] == [old_snapshot_dump]
    assert updated.decisions[0].model_dump() == old_decision_dump

    # API / model serialization keeps additional_evidence intact across persistence/reload.
    roundtrip = SharedProjectContext.model_validate_json(updated.model_dump_json())
    roundtrip_req08 = next(
        r for r in roundtrip.requirements if r.requirement_id == "REQ-08"
    )
    assert roundtrip_req08.additional_evidence == [FOLLOWUP_QUOTE]
    assert roundtrip_req08.source_quote == ""
    assert roundtrip_req08.state == "Missing"

    client = TestClient(create_app())
    api_resp = client.post(
        "/api/v1/diff",
        json=DiffRequest(
            project_context=ctx,
            action="apply_gate",
            gate_decision=GateDecisionInput(
                action="RequestClarification",
                conflict_resolutions=[],
                approved_req_ids=["REQ-08"],
                rejected_req_ids=[],
                reviewer="Reviewer",
                note="Clarify account registration scope.",
            ),
        ).model_dump(),
    )
    assert api_resp.status_code == 200
    api_reqs = {
        r["requirement_id"]: r for r in api_resp.json()["project_context"]["requirements"]
    }
    assert api_reqs["REQ-08"]["additional_evidence"] == [FOLLOWUP_QUOTE]
    assert api_reqs["REQ-08"]["source_quote"] == ""
    assert api_reqs["REQ-08"]["state"] == "Missing"
    assert api_reqs["REQ-13"]["state"] == "Unclear"
    assert api_reqs["REQ-15"]["state"] == "Unclear"
    assert api_reqs["REQ-13"]["additional_evidence"] == []
    assert api_reqs["REQ-15"]["additional_evidence"] == []


async def test_m4_verified_missing_update_attaches_evidence_without_rewriting_requirement() -> None:
    req08 = _req(
        "REQ-08",
        "Guest vs Account Checkout Rules",
        "Guest checkout and account rules are omitted.",
        "",
        state="Missing",
        approval_status="Pending",
        quote_verified=False,
        category="role",
    )
    snapshot = VersionSnapshot(
        version=1,
        trigger_action="M1_ANALYZE",
        summary="Original snapshot",
        requirements=[req08.model_copy(deep=True)],
        interpretations=[],
        decisions=[],
        conflicts=[],
        bqs_score=70.0,
        assumption_unconfirmed_pct=30.0,
    )
    ctx = SharedProjectContext(
        project_id="p-m4-evidence",
        name="Duplicate Detection Test 4",
        version=1,
        raw_inputs=[RawClientInput(input_id="IN-01", text="Initial.")],
        requirements=[req08],
        snapshots=[snapshot],
    )
    change = {
        "change_kind": "modification",
        "target_requirement_id": "REQ-08",
        "title": "Guest vs Account Checkout Rules",
        "proposed_description": "Customers can register, sign in, manage accounts, including guest checkout.",
        "category": "role",
        "source_quote": FOLLOWUP_QUOTE,
        "depends_on": [],
        "conflict_explanation": "",
        "proposed_resolution": "",
    }
    resp = await run_m4_reconcile(
        ReconcileRequest(project_context=ctx, reply_text=FOLLOWUP_QUOTE),
        StubLLM([change]),  # type: ignore[arg-type]
    )
    updated_req = resp.project_context.requirements[0]
    assert updated_req.requirement_id == "REQ-08"
    assert updated_req.title == req08.title
    assert updated_req.description == req08.description
    assert updated_req.source_quote == ""
    assert updated_req.state == "Missing"
    assert updated_req.approval_status == "Pending"
    assert updated_req.quote_verified is False
    assert updated_req.additional_evidence == [FOLLOWUP_QUOTE]

    pending = resp.project_context.pending_diff
    assert pending is not None
    line = pending.lines[0]
    assert line.change_type == "modified"
    assert line.proposed_state == "Unclear"
    assert line.source_quote == FOLLOWUP_QUOTE
    assert line.quote_verified is True
    staged = pending.proposed_requirements[0]
    assert staged.state == "Unclear"
    assert staged.approval_status == "Pending"
    assert staged.additional_evidence == [FOLLOWUP_QUOTE]
    assert resp.project_context.snapshots[0].model_dump() == snapshot.model_dump()

    clarified = run_m5_diff_gate(
        DiffRequest(
            project_context=resp.project_context,
            action="apply_gate",
            gate_decision=GateDecisionInput(
                action="RequestClarification",
                conflict_resolutions=[],
                approved_req_ids=["REQ-08"],
                rejected_req_ids=[],
                reviewer="Reviewer",
                note="Clarify account registration.",
            ),
        )
    )
    final_req = clarified.project_context.requirements[0]
    assert final_req.additional_evidence == [FOLLOWUP_QUOTE]
    assert final_req.source_quote == ""
    assert final_req.state == "Missing"
    assert final_req.approval_status == "NeedsClarification"
    assert clarified.project_context.snapshots[0].model_dump() == snapshot.model_dump()


def test_request_clarification_conflict_card_attaches_verified_client_statement() -> None:
    req08 = _req(
        "REQ-08",
        "Guest vs Account Checkout Rules",
        "Guest checkout and account rules are omitted.",
        "",
        state="Missing",
        approval_status="Pending",
        quote_verified=False,
        category="role",
    )
    card = ConflictCard(
        conflict_id="CONF-01",
        affected_requirement_ids=["REQ-08"],
        original_approved_statement="Guest checkout and account rules are omitted.",
        new_client_statement=FOLLOWUP_QUOTE,
        new_input_id="IN-02",
        new_quote_verified=True,
        conflict_explanation="Contradicts prior account handling.",
        downstream_impact=[],
        current_version=1,
        previous_state="Missing",
        proposed_resolution="Clarify account rules.",
        status="Open",
    )
    snapshot = VersionSnapshot(
        version=1,
        trigger_action="M1_ANALYZE",
        summary="Original snapshot",
        requirements=[req08.model_copy(deep=True)],
        interpretations=[],
        decisions=[],
        conflicts=[],
        bqs_score=70.0,
        assumption_unconfirmed_pct=30.0,
    )
    ctx = SharedProjectContext(
        project_id="p-conflict-evidence",
        name="Clarification Evidence Conflict",
        version=1,
        requirements=[req08.model_copy(update={"state": "Conflict"})],
        conflicts=[card],
        snapshots=[snapshot],
        raw_inputs=[RawClientInput(input_id="IN-02", text=FOLLOWUP_QUOTE)],
    )
    computed = run_m5_diff_gate(DiffRequest(project_context=ctx, action="compute"))
    clarified = run_m5_diff_gate(
        DiffRequest(
            project_context=computed.project_context,
            action="apply_gate",
            gate_decision=GateDecisionInput(
                action="RequestClarification",
                conflict_resolutions=[],
                approved_req_ids=[],
                rejected_req_ids=[],
                reviewer="Reviewer",
                note="Clarify account handling.",
            ),
        )
    )
    final_req = clarified.project_context.requirements[0]
    assert final_req.source_quote == ""
    assert final_req.description == "Guest checkout and account rules are omitted."
    assert final_req.additional_evidence == [FOLLOWUP_QUOTE]
    assert final_req.state == "Unclear"
    assert final_req.approval_status == "NeedsClarification"
    assert clarified.project_context.snapshots[0].model_dump() == snapshot.model_dump()
    assert clarified.snapshot_created is not None
