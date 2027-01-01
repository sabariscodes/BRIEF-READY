from __future__ import annotations

from typing import Any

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
from app.services.m5_diff_gate import compute_diff_from_context, run_m5_diff_gate


def _req(
    requirement_id: str,
    title: str,
    description: str,
    source_quote: str,
    *,
    state: str = "Confirmed",
    approval_status: str = "Pending",
    depends_on: list[str] | None = None,
    quote_verified: bool = True,
    version: int = 1,
    category: str = "functional",
    verification_note: str | None = None,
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
        depends_on=depends_on or [],
        version=version,
        quote_verified=quote_verified,
        review_flagged=not quote_verified,
        verification_note=verification_note,
    )


class StubLLM:
    provider_name = "Gemini"

    def __init__(self, changes: list[dict[str, Any]]) -> None:
        self.changes = changes

    async def reconcile_reply(
        self, reply_text: str, existing_requirements: list[RequirementNode]
    ) -> dict[str, Any]:
        return {"changes": self.changes}


def _snapshot(
    version: int,
    requirements: list[RequirementNode],
    *,
    decisions: list[DecisionRecord] | None = None,
) -> VersionSnapshot:
    return VersionSnapshot(
        version=version,
        trigger_action="M1_ANALYZE",
        summary="Base snapshot",
        requirements=[r.model_copy(deep=True) for r in requirements],
        interpretations=[],
        decisions=[d.model_copy(deep=True) for d in (decisions or [])],
        conflicts=[],
        bqs_score=70.0,
        assumption_unconfirmed_pct=30.0,
    )


def _test4_context() -> SharedProjectContext:
    base_reqs = [
        _req(
            "REQ-01",
            "Online shopping website deliverable",
            "Build an online shopping website deliverable.",
            "online shopping website",
            approval_status="Pending",
            category="deliverable",
        ),
        _req(
            "REQ-02",
            "Browse products",
            "Customers should be able to browse products.",
            "browse products",
            approval_status="Pending",
        ),
        _req(
            "REQ-03",
            "Add products to cart",
            "Customers should be able to add products to cart.",
            "add items to cart",
            approval_status="Pending",
        ),
        _req(
            "REQ-04",
            "Proceed to checkout",
            "Customers should be able to proceed to checkout.",
            "proceed to checkout",
            approval_status="Pending",
            depends_on=["REQ-03"],
        ),
        _req(
            "REQ-05",
            "Secure payments",
            "Secure payments integration details are unclear.",
            "secure payments",
            state="Unclear",
            approval_status="Pending",
        ),
        _req(
            "REQ-06",
            "Fast delivery",
            "Fast delivery fulfillment details are unclear.",
            "fast delivery",
            state="Unclear",
            approval_status="Pending",
        ),
        _req(
            "REQ-08",
            "User account and authentication rules",
            "User account and authentication rules are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            category="role",
            verification_note="Omitted in original client text (Missing requirement); requires client confirmation.",
        ),
        _req(
            "REQ-09",
            "Hosting and infrastructure environment",
            "Hosting and infrastructure environment details are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            category="constraint",
            verification_note="Omitted in original client text (Missing requirement); requires client confirmation.",
        ),
    ]
    old_decision = DecisionRecord(
        decision_id="DEC-001",
        requirement_id="REQ-02",
        alternatives=["Reading A", "Reading B"],
        evaluation_results=[],
        selected_option="Reading A (Product Browsing)",
        rationale="Initial browsing decision.",
        owner="Reviewer",
        timestamp="2026-01-01T00:00:00+00:00",
        priority_score=0.5,
        context_version=1,
    )
    current_reqs = [
        *[r.model_copy(deep=True) for r in base_reqs],
        _req(
            "REQ-13",
            "Data Retention Policy",
            "Define how long customer and order data is retained.",
            "The system must define how long customer and order data is retained.",
            state="Unclear",
            approval_status="Pending",
            category="constraint",
        ),
        _req(
            "REQ-15",
            "Cloud Hosting Platform Deployment",
            "The website must support deployment on a cloud hosting platform.",
            "The website must support deployment on a cloud hosting platform.",
            state="Unclear",
            approval_status="Pending",
            category="constraint",
        ),
    ]
    base_snapshot = _snapshot(1, base_reqs, decisions=[old_decision])
    followup_snapshot = _snapshot(1, current_reqs, decisions=[old_decision])
    return SharedProjectContext(
        project_id="p-diff-test4",
        name="Duplicate Detection Test 4 - Retest",
        version=1,
        raw_inputs=[
            RawClientInput(input_id="IN-01", text="Initial requirements."),
            RawClientInput(
                input_id="IN-02",
                text=(
                    "The system must define how long customer and order data is retained. "
                    "The website must support deployment on a cloud hosting platform."
                ),
            ),
        ],
        requirements=current_reqs,
        decisions=[old_decision],
        snapshots=[base_snapshot, followup_snapshot],
    )


def test_compute_diff_test4_marks_only_genuinely_new_requirements_added_and_keeps_others_unchanged() -> None:
    ctx = _test4_context()
    before_reqs = [r.model_dump() for r in ctx.requirements]
    before_snapshots = [s.model_dump() for s in ctx.snapshots]
    before_decisions = [d.model_dump() for d in ctx.decisions]

    resp = run_m5_diff_gate(DiffRequest(project_context=ctx, action="compute"))
    diff = resp.scope_diff

    assert diff.diff_id == "DIFF-02"
    assert diff.base_version == 1
    assert diff.proposed_version == 2
    assert diff.summary["added"] == 2
    assert diff.summary["modified"] == 0
    assert diff.summary["conflicting"] == 0
    assert diff.summary["removed"] == 0
    assert diff.summary["unchanged"] == 8

    by_id = {line.requirement_id: line for line in diff.lines}
    for rid in ("REQ-01", "REQ-02", "REQ-03", "REQ-04", "REQ-05", "REQ-06", "REQ-08", "REQ-09"):
        assert by_id[rid].change_type == "unchanged"
        assert by_id[rid].previous_text == by_id[rid].proposed_text

    added13 = by_id["REQ-13"]
    assert added13.change_type == "added"
    assert added13.previous_text is None
    assert added13.proposed_text == "Define how long customer and order data is retained."
    assert added13.source_quote == "The system must define how long customer and order data is retained."
    assert added13.quote_verified is True
    assert added13.change_reason

    added15 = by_id["REQ-15"]
    assert added15.change_type == "added"
    assert added15.previous_text is None
    assert added15.proposed_text == "The website must support deployment on a cloud hosting platform."
    assert added15.source_quote == "The website must support deployment on a cloud hosting platform."
    assert added15.quote_verified is True
    assert added15.change_reason

    assert resp.project_context.requirements[0].model_dump() == before_reqs[0]
    assert [r.model_dump() for r in resp.project_context.requirements] == before_reqs
    assert [s.model_dump() for s in ctx.snapshots] == before_snapshots
    assert [s.model_dump() for s in resp.project_context.snapshots] == before_snapshots
    assert [d.model_dump() for d in ctx.decisions] == before_decisions

    reqs_by_id = {r.requirement_id: r for r in resp.project_context.requirements}
    assert reqs_by_id["REQ-08"].state == "Missing"
    assert reqs_by_id["REQ-08"].source_quote == ""
    assert reqs_by_id["REQ-08"].quote_verified is False
    assert reqs_by_id["REQ-09"].state == "Missing"
    assert reqs_by_id["REQ-09"].source_quote == ""
    assert reqs_by_id["REQ-02"].source_quote == "browse products"
    assert reqs_by_id["REQ-01"].depends_on == []
    assert reqs_by_id["REQ-04"].depends_on == ["REQ-03"]


def test_compute_diff_detects_modified_description_with_previous_proposed_and_reason() -> None:
    base = _req(
        "REQ-02",
        "Browse products",
        "Customers should be able to browse products.",
        "browse products",
        state="Unclear",
        approval_status="Pending",
    )
    current = base.model_copy(
        update={
            "description": "Customers should be able to browse products by category.",
            "source_quote": "browse products by category",
            "quote_verified": True,
        }
    )
    ctx = SharedProjectContext(
        project_id="p-diff-mod",
        name="Diff Modified",
        version=1,
        requirements=[current],
        snapshots=[_snapshot(1, [base])],
    )
    diff = compute_diff_from_context(ctx)
    line = diff.lines[0]
    assert line.change_type == "modified"
    assert line.previous_text == "Customers should be able to browse products."
    assert line.proposed_text == "Customers should be able to browse products by category."
    assert line.source_quote == "browse products by category"
    assert line.quote_verified is True
    assert "description" in (line.change_reason or "")
    assert "source quote" in (line.change_reason or "")
    assert diff.summary["modified"] == 1


def test_compute_diff_detects_conflicting_update_and_preserves_original_evidence() -> None:
    base = _req(
        "REQ-02",
        "Simple checkout",
        "Guest checkout approved.",
        "guest checkout",
        state="Confirmed",
        approval_status="Approved",
    )
    current = base.model_copy(update={"state": "Conflict"})
    card = ConflictCard(
        conflict_id="CONF-01",
        affected_requirement_ids=["REQ-02"],
        original_approved_statement="Guest checkout approved.",
        new_client_statement="Customers should track previous orders in accounts.",
        new_input_id="IN-02",
        new_quote_verified=True,
        conflict_explanation="Contradicts guest checkout approval.",
        downstream_impact=[],
        current_version=1,
        previous_state="Confirmed",
        proposed_resolution="Clarify checkout flow.",
        status="Open",
    )
    ctx = SharedProjectContext(
        project_id="p-diff-conflict",
        name="Diff Conflict",
        version=1,
        requirements=[current],
        conflicts=[card],
        snapshots=[_snapshot(1, [base])],
    )
    diff = compute_diff_from_context(ctx)
    line = diff.lines[0]
    assert line.change_type == "conflicting"
    assert line.conflict_id == "CONF-01"
    assert line.previous_text == "Guest checkout approved."
    assert line.proposed_text == "Customers should track previous orders in accounts."
    assert line.source_quote == "Customers should track previous orders in accounts."
    assert line.quote_verified is True
    assert "CONF-01" in (line.change_reason or "")
    assert current.description == "Guest checkout approved."
    assert current.source_quote == "guest checkout"


def test_compute_diff_preserves_added_unverified_quote_status() -> None:
    base = _req("REQ-01", "Catalog", "Browse catalog.", "catalog")
    new_req = _req(
        "REQ-02",
        "Loyalty Program",
        "Add loyalty program.",
        "fabricated loyalty wording",
        state="Unclear",
        approval_status="Pending",
        quote_verified=False,
    )
    ctx = SharedProjectContext(
        project_id="p-diff-added-unverified",
        name="Added Unverified",
        version=1,
        requirements=[base, new_req],
        snapshots=[_snapshot(1, [base])],
    )
    diff = compute_diff_from_context(ctx)
    by_id = {l.requirement_id: l for l in diff.lines}
    added = by_id["REQ-02"]
    assert added.change_type == "added"
    assert added.source_quote == "fabricated loyalty wording"
    assert added.quote_verified is False
    assert by_id["REQ-01"].change_type == "unchanged"


def test_compute_diff_does_not_modify_missing_requirement_without_verified_evidence() -> None:
    base = _req(
        "REQ-08",
        "User account rules",
        "User account rules are omitted.",
        "",
        state="Missing",
        approval_status="Pending",
        quote_verified=False,
        category="role",
    )
    current = base.model_copy(
        update={"description": "User account rules were changed without verified evidence."}
    )
    ctx = SharedProjectContext(
        project_id="p-diff-missing",
        name="Missing Guard",
        version=1,
        requirements=[current],
        snapshots=[_snapshot(1, [base])],
    )
    diff = compute_diff_from_context(ctx)
    line = diff.lines[0]
    assert line.change_type == "unchanged"
    assert line.previous_text == base.description
    assert line.proposed_text == base.description
    assert diff.summary["modified"] == 0
    assert current.state == "Missing"
    assert current.source_quote == ""
    assert current.quote_verified is False


async def test_m4_missing_update_requires_verified_evidence_and_noop_modification_is_not_staged() -> None:
    missing = _req(
        "REQ-08",
        "User account and authentication rules",
        "User account and authentication rules are omitted.",
        "",
        state="Missing",
        approval_status="Pending",
        quote_verified=False,
        category="role",
    )
    unverified_ctx = SharedProjectContext(
        project_id="p-m4-missing-unverified",
        name="Missing Update Guard",
        version=1,
        requirements=[missing],
    )
    unverified_change = {
        "change_kind": "modification",
        "target_requirement_id": "REQ-08",
        "title": "User account and authentication rules",
        "proposed_description": "User accounts must be verified by admin.",
        "category": "role",
        "source_quote": "",
        "depends_on": [],
        "conflict_explanation": "",
        "proposed_resolution": "",
    }
    resp_unverified = await run_m4_reconcile(
        ReconcileRequest(project_context=unverified_ctx, reply_text="Please update account rules."),
        StubLLM([unverified_change]),  # type: ignore[arg-type]
    )
    diff = resp_unverified.project_context.pending_diff
    assert diff is not None
    line = next(l for l in diff.lines if l.requirement_id == "REQ-08")
    assert line.change_type == "unchanged"
    assert diff.summary["modified"] == 0
    current = resp_unverified.project_context.requirements[0]
    assert current.state == "Missing"
    assert current.source_quote == ""
    assert current.approval_status == "Pending"
    assert current.description == "User account and authentication rules are omitted."
    assert resp_unverified.proposed_changes_count == 0
    assert any("[MISSING_REQUIREMENT_UPDATE_IGNORED]" in w for w in resp_unverified.reply_quote_warnings)

    verified_ctx = SharedProjectContext(
        project_id="p-m4-missing-verified",
        name="Verified Missing Update",
        version=1,
        requirements=[missing.model_copy(deep=True)],
    )
    verified_change = {
        "change_kind": "modification",
        "target_requirement_id": "REQ-08",
        "title": "User account and authentication rules",
        "proposed_description": "Customers register and sign in to manage accounts; guest checkout is supported.",
        "category": "role",
        "source_quote": "customers register, sign in, and manage accounts; guest checkout is supported",
        "depends_on": [],
        "conflict_explanation": "",
        "proposed_resolution": "",
    }
    reply_text = "Customers register, sign in, and manage accounts; guest checkout is supported."
    resp_verified = await run_m4_reconcile(
        ReconcileRequest(project_context=verified_ctx, reply_text=reply_text),
        StubLLM([verified_change]),  # type: ignore[arg-type]
    )
    verified_diff = resp_verified.project_context.pending_diff
    assert verified_diff is not None
    vline = next(l for l in verified_diff.lines if l.requirement_id == "REQ-08")
    assert vline.change_type == "modified"
    assert vline.quote_verified is True
    assert vline.proposed_state == "Unclear"
    assert vline.previous_text == missing.description
    assert vline.proposed_text.startswith("Customers register")
    assert vline.change_reason and "Missing" in vline.change_reason
    current_verified = resp_verified.project_context.requirements[0]
    assert current_verified.state == "Missing"
    assert current_verified.source_quote == ""
    assert current_verified.approval_status == "Pending"
    staged = next(
        r for r in verified_diff.proposed_requirements if r.requirement_id == "REQ-08"
    )
    assert staged.state == "Unclear"
    assert staged.approval_status == "Pending"
    assert staged.quote_verified is True

    noop_ctx = SharedProjectContext(
        project_id="p-m4-noop",
        name="Noop Modification",
        version=1,
        requirements=[
            _req(
                "REQ-05",
                "Secure payments",
                "Secure payments integration details are unclear.",
                "secure payments",
                state="Unclear",
                approval_status="Pending",
            )
        ],
    )
    noop_change = {
        "change_kind": "modification",
        "target_requirement_id": "REQ-05",
        "title": "Secure payments",
        "proposed_description": "Secure payments integration details are unclear.",
        "category": "functional",
        "source_quote": "secure payments",
        "depends_on": [],
        "conflict_explanation": "",
        "proposed_resolution": "",
    }
    resp_noop = await run_m4_reconcile(
        ReconcileRequest(project_context=noop_ctx, reply_text="Keep secure payments as is."),
        StubLLM([noop_change]),  # type: ignore[arg-type]
    )
    noop_diff = resp_noop.project_context.pending_diff
    assert noop_diff is not None
    noop_line = next(l for l in noop_diff.lines if l.requirement_id == "REQ-05")
    assert noop_line.change_type == "unchanged"
    assert noop_diff.summary["modified"] == 0
    assert resp_noop.proposed_changes_count == 0


def test_compute_refreshes_stale_computed_diff_without_reply_source_input() -> None:
    ctx = _test4_context()
    buggy_lines = []
    for r in ctx.requirements:
        buggy_lines.append(
            {
                "requirement_id": r.requirement_id,
                "title": r.title,
                "change_type": "modified",
                "previous_text": r.description,
                "proposed_text": r.description,
                "previous_state": r.state,
                "proposed_state": r.state,
                "source_quote": r.source_quote,
                "quote_verified": r.quote_verified,
                "downstream_impact": [],
                "conflict_id": None,
                "change_reason": None,
            }
        )
    old_pending = ScopeDiffProposal(
        diff_id="DIFF-02",
        base_version=1,
        proposed_version=2,
        source_input_id="",
        workflow_stage="DiffGenerated",
        lines=[ScopeDiffLine(**line) for line in buggy_lines],
        summary={
            "added": 0,
            "modified": 10,
            "removed": 0,
            "conflicting": 0,
            "unchanged": 0,
        },
        proposed_requirements=[r.model_copy(deep=True) for r in ctx.requirements],
    )
    ctx_with_stale = ctx.model_copy(update={"pending_diff": old_pending})
    refreshed = run_m5_diff_gate(
        DiffRequest(project_context=ctx_with_stale, action="compute")
    ).scope_diff
    assert refreshed.diff_id == "DIFF-02"
    assert refreshed.summary["added"] == 2
    assert refreshed.summary["modified"] == 0
    assert refreshed.summary["conflicting"] == 0
    assert refreshed.summary["unchanged"] == 8
    by_id = {line.requirement_id: line for line in refreshed.lines}
    assert by_id["REQ-13"].change_type == "added"
    assert by_id["REQ-15"].change_type == "added"
    assert by_id["REQ-01"].change_type == "unchanged"


def test_compute_diff_recompute_is_idempotent_and_selective_merge_works() -> None:
    ctx = _test4_context()
    first = run_m5_diff_gate(DiffRequest(project_context=ctx, action="compute"))
    assert first.project_context.pending_diff is not None
    first_ids = [(l.requirement_id, l.change_type) for l in first.scope_diff.lines]

    second = run_m5_diff_gate(
        DiffRequest(project_context=first.project_context, action="compute")
    )
    second_ids = [(l.requirement_id, l.change_type) for l in second.scope_diff.lines]
    assert second_ids == first_ids
    assert len(second_ids) == len(set(second_ids))
    assert second.scope_diff.summary == first.scope_diff.summary

    merge = run_m5_diff_gate(
        DiffRequest(
            project_context=first.project_context,
            action="apply_gate",
            gate_decision=GateDecisionInput(
                action="ApproveMerge",
                conflict_resolutions=[],
                approved_req_ids=["REQ-13"],
                rejected_req_ids=[],
                reviewer="Reviewer",
                note="Approve Data Retention only",
            ),
        )
    )
    merged_reqs = {r.requirement_id: r for r in merge.project_context.requirements}
    assert merged_reqs["REQ-13"].state == "Confirmed"
    assert merged_reqs["REQ-13"].approval_status == "Approved"
    assert merged_reqs["REQ-15"].state == "Unclear"
    assert merged_reqs["REQ-15"].approval_status == "Pending"
    assert merge.snapshot_created is not None
    assert merge.project_context.version == 2
    remaining = merge.project_context.pending_diff
    assert remaining is not None
    pending_types = {l.requirement_id: l.change_type for l in remaining.lines}
    assert pending_types["REQ-15"] == "added"
    old_snapshot = next(s for s in merge.project_context.snapshots if s.version == 1)
    assert len(old_snapshot.requirements) == 8
