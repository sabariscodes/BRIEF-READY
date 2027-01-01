from __future__ import annotations

from typing import Any

from app.models.schemas import (
    AnalyzeRequest,
    DecisionRecord,
    RawClientInput,
    ReconcileRequest,
    RequirementNode,
    RequirementRevision,
    SharedProjectContext,
    VersionSnapshot,
)
from app.services.m1_classification import run_m1_classification
from app.services.m4_reconcile import run_m4_reconcile
from app.services.requirement_integrity import compare_requirements


def _req(
    requirement_id: str,
    title: str,
    description: str,
    source_quote: str,
    *,
    state: str = "Confirmed",
    approval_status: str = "Approved",
    depends_on: list[str] | None = None,
    version: int = 1,
    history: list[RequirementRevision] | None = None,
    quote_verified: bool = True,
    verification_note: str | None = None,
    category: str = "functional",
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
        history=history or [],
        quote_verified=quote_verified,
        review_flagged=not quote_verified,
        verification_note=verification_note,
    )


class StubLLM:
    provider_name = "Gemini"

    def __init__(
        self,
        *,
        requirements: list[dict[str, Any]] | None = None,
        changes: list[dict[str, Any]] | None = None,
    ) -> None:
        self.requirements = requirements or []
        self.changes = changes or []

    async def extract_requirements(self, raw_text: str) -> dict[str, Any]:
        return {"requirements": self.requirements}

    async def reconcile_reply(
        self, reply_text: str, existing_requirements: list[RequirementNode]
    ) -> dict[str, Any]:
        return {"changes": self.changes}


def _followup_context() -> SharedProjectContext:
    browse_rev = RequirementRevision(
        version=2,
        title="Browse Products",
        description="Customers should be able to browse products.",
        state="Confirmed",
        approval_status="Approved",
        source_quote="Customers should be able to browse products.",
        quote_verified=True,
        change_reason="Original human approval",
    )
    requirements = [
        _req(
            "REQ-01",
            "Product Catalog",
            "Browse and search the product catalog.",
            "product catalog",
        ),
        _req(
            "REQ-02",
            "Browse Products",
            "Customers should be able to browse products.",
            "Customers should be able to browse products.",
            version=2,
            history=[browse_rev],
        ),
        _req(
            "REQ-03",
            "Cart Management",
            "Add and manage products in a shopping cart.",
            "add items to cart",
        ),
        _req(
            "REQ-04",
            "Guest Checkout",
            "Complete checkout without account registration.",
            "guest checkout",
        ),
        _req(
            "REQ-05",
            "Secure Payments",
            "Process card payments securely.",
            "secure payments",
        ),
        _req(
            "REQ-06",
            "Order Confirmation",
            "Send order confirmation email after purchase.",
            "order confirmation",
        ),
        _req(
            "REQ-07",
            "Payment Gateway Integration",
            "Payment gateway integration details are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            verification_note="Omitted in original client text (Missing requirement); requires client confirmation.",
        ),
        _req(
            "REQ-08",
            "User Authentication",
            "User authentication details are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            verification_note="Omitted in original client text (Missing requirement); requires client confirmation.",
        ),
        _req(
            "REQ-09",
            "Hosting Infrastructure",
            "Hosting infrastructure details are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            verification_note="Omitted in original client text (Missing requirement); requires client confirmation.",
        ),
    ]
    old_decision = DecisionRecord(
        decision_id="DEC-001",
        requirement_id="REQ-02",
        alternatives=["Reading A", "Reading B"],
        evaluation_results=[],
        selected_option="Reading A (Standard Catalog Browsing)",
        rationale="Original browsing scope approved.",
        owner="Original Reviewer",
        timestamp="2026-01-01T00:00:00+00:00",
        priority_score=0.4,
        context_version=1,
    )
    snapshot = VersionSnapshot(
        version=1,
        trigger_action="M3_HUMAN_DECISION",
        summary="Original approved requirement snapshot",
        requirements=[r.model_copy(deep=True) for r in requirements],
        interpretations=[],
        decisions=[old_decision.model_copy(deep=True)],
        conflicts=[],
        bqs_score=80.0,
        assumption_unconfirmed_pct=20.0,
    )
    return SharedProjectContext(
        project_id="p-followup-duplicates",
        name="Requirement Integrity Test",
        version=2,
        raw_inputs=[
            RawClientInput(
                input_id="IN-01",
                text="Customers should be able to browse products.",
            )
        ],
        requirements=requirements,
        decisions=[old_decision],
        snapshots=[snapshot],
    )


def _duplicate_addition_changes() -> list[dict[str, Any]]:
    return [
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Browse Products",
            "proposed_description": "Customers should be able to browse products.",
            "category": "functional",
            "source_quote": "Customers must be able to browse products.",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Product Browsing",
            "proposed_description": "The website must allow customers to browse products.",
            "category": "functional",
            "source_quote": "The website must allow customers to browse products.",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Product Filtering",
            "proposed_description": "Customers must be able to filter products by category.",
            "category": "functional",
            "source_quote": "Customers must be able to filter products by category.",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
    ]


def _missing_regeneration_changes() -> list[dict[str, Any]]:
    return [
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Payment Gateway Integration",
            "proposed_description": "Payment gateway integration details are omitted.",
            "category": "constraint",
            "source_quote": "",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "User Authentication",
            "proposed_description": "User authentication details are omitted.",
            "category": "role",
            "source_quote": "",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Hosting Infrastructure",
            "proposed_description": "Hosting infrastructure details are omitted.",
            "category": "constraint",
            "source_quote": "",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
    ]


FEEDBACK_TEXT = (
    "Customers must be able to browse products. "
    "The website must allow customers to browse products. "
    "Customers must be able to filter products by category."
)


async def test_m4_suppresses_exact_and_near_duplicate_notes_and_records_evidence() -> None:
    ctx = _followup_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_decision_dump = ctx.decisions[0].model_dump()
    old_browse = next(r for r in ctx.requirements if r.requirement_id == "REQ-02")

    resp = await run_m4_reconcile(
        ReconcileRequest(project_context=ctx, reply_text=FEEDBACK_TEXT),
        StubLLM(changes=_duplicate_addition_changes()),  # type: ignore[arg-type]
    )

    reqs = {r.requirement_id: r for r in resp.project_context.requirements}
    assert set(reqs) == {f"REQ-{i:02d}" for i in range(1, 10)}
    pending = resp.project_context.pending_diff
    assert pending is not None
    existing_ids = {r.requirement_id for r in ctx.requirements}
    new_requirements = [
        r for r in pending.proposed_requirements if r.requirement_id not in existing_ids
    ]
    assert len(new_requirements) == 1
    added = new_requirements[0]
    assert added.requirement_id == "REQ-10"
    assert added.title == "Product Filtering"
    assert added.approval_status == "Pending"
    assert added.source_quote == "Customers must be able to filter products by category."
    assert added.quote_verified is True
    assert resp.proposed_changes_count == 1

    browse = reqs["REQ-02"]
    assert browse.title == old_browse.title
    assert browse.description == old_browse.description
    assert browse.state == "Confirmed"
    assert browse.approval_status == "Approved"
    assert browse.version == old_browse.version
    assert browse.history == old_browse.history
    assert browse.depends_on == old_browse.depends_on
    assert browse.source_quote == "Customers should be able to browse products."
    assert browse.additional_evidence == [
        "Customers must be able to browse products.",
        "The website must allow customers to browse products.",
    ]

    suppressed = [w for w in resp.reply_quote_warnings if "[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w]
    assert len(suppressed) == 2
    assert all("additional evidence recorded against REQ-02" in w for w in suppressed)
    assert all("Product Filtering" not in w for w in suppressed)
    assert len([l for l in pending.lines if l.change_type == "added"]) == 1
    assert resp.project_context.decisions[0].model_dump() == old_decision_dump
    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump
    assert len(resp.project_context.snapshots) == 1


async def test_m4_does_not_regenerate_existing_missing_requirements() -> None:
    ctx = _followup_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_missing = {
        r.requirement_id: r.model_dump()
        for r in ctx.requirements
        if r.requirement_id in {"REQ-07", "REQ-08", "REQ-09"}
    }
    reply_text = "Please confirm the remaining gaps: payment gateway integration, user authentication, hosting infrastructure."

    resp = await run_m4_reconcile(
        ReconcileRequest(project_context=ctx, reply_text=reply_text),
        StubLLM(changes=_missing_regeneration_changes()),  # type: ignore[arg-type]
    )

    reqs = {r.requirement_id: r for r in resp.project_context.requirements}
    assert set(reqs) == {f"REQ-{i:02d}" for i in range(1, 10)}
    for rid in ("REQ-07", "REQ-08", "REQ-09"):
        current = reqs[rid]
        assert current.state == "Missing"
        assert current.approval_status == "Pending"
        assert current.source_quote == ""
        assert current.additional_evidence == []
        assert current.model_dump() == old_missing[rid]
        assert current.version == 1

    suppressed = [w for w in resp.reply_quote_warnings if "[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w]
    assert len(suppressed) == 3
    assert all("existing Missing requirement was not regenerated" in w for w in suppressed)
    assert all("REQ-07" in w or "REQ-08" in w or "REQ-09" in w for w in suppressed)
    pending = resp.project_context.pending_diff
    assert pending is not None
    assert [l for l in pending.lines if l.change_type == "added"] == []
    assert resp.proposed_changes_count == 0
    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump


def _live_intake_context() -> SharedProjectContext:
    requirements = [
        _req("REQ-01", "Product Catalog", "Browse and search the product catalog.", "product catalog"),
        _req(
            "REQ-02",
            "Browse Products",
            "Customers should be able to browse products.",
            "Customers should be able to browse products.",
        ),
        _req("REQ-03", "Cart Management", "Add and manage products in a shopping cart.", "add items to cart"),
        _req("REQ-04", "Guest Checkout", "Complete checkout without account registration.", "guest checkout"),
        _req("REQ-05", "Secure Payments", "Process card payments securely.", "secure payments"),
        _req("REQ-06", "Order Confirmation", "Send order confirmation email after purchase.", "order confirmation"),
        _req(
            "REQ-07",
            "Payment Gateway Integration",
            "Payment gateway integration details are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            category="constraint",
        ),
        _req("REQ-08", "Order Tracking", "Provide order tracking and shipment status.", "order tracking"),
        _req("REQ-09", "Refund Processing", "Support admin refund processing.", "refund processing"),
        _req("REQ-10", "Email Receipts", "Send email receipts for purchases.", "email receipts"),
        _req("REQ-11", "Admin Dashboard", "Provide an admin management dashboard.", "admin dashboard"),
        _req(
            "REQ-12",
            "User Authentication and Account Rules",
            "User authentication and account rules are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            category="role",
            verification_note="Omitted in original client text (Missing requirement); requires client confirmation.",
        ),
        _req(
            "REQ-13",
            "Hosting Infrastructure and Deployment",
            "Hosting infrastructure and deployment details are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            category="constraint",
            verification_note="Omitted in original client text (Missing requirement); requires client confirmation.",
        ),
    ]
    snapshot = VersionSnapshot(
        version=1,
        trigger_action="M1_ANALYZE",
        summary="Initial requirement extraction snapshot",
        requirements=[r.model_copy(deep=True) for r in requirements],
        interpretations=[],
        decisions=[],
        conflicts=[],
        bqs_score=75.0,
        assumption_unconfirmed_pct=25.0,
    )
    return SharedProjectContext(
        project_id="p-live-integrity",
        name="Requirement Integrity Test",
        version=1,
        raw_inputs=[
            RawClientInput(
                input_id="IN-01",
                text="Customers should be able to browse products.",
            )
        ],
        requirements=requirements,
        snapshots=[snapshot],
    )


def _live_followup_raw_requirements() -> list[dict[str, Any]]:
    return [
        {
            "requirement_id": "REQ-01",
            "title": "Browse Products",
            "description": "Customers should be able to browse products.",
            "category": "functional",
            "source_quote": "Customers must be able to browse products.",
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-02",
            "title": "Product Browsing",
            "description": "The website must allow customers to browse products.",
            "category": "functional",
            "source_quote": "The website must allow customers to browse products.",
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-03",
            "title": "User Authentication and Account Management",
            "description": "User authentication and account management requirements are omitted.",
            "category": "role",
            "source_quote": "",
            "state": "Missing",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-04",
            "title": "Hosting and Deployment Target",
            "description": "Hosting and deployment target details are omitted.",
            "category": "constraint",
            "source_quote": "",
            "state": "Missing",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-05",
            "title": "Data Retention Policy",
            "description": "Data retention policy details are omitted.",
            "category": "constraint",
            "source_quote": "",
            "state": "Missing",
            "depends_on": [],
            "ambiguous_terms": [],
        },
    ]


async def test_m1_live_add_to_existing_intake_suppresses_req16_and_req17_duplicates() -> None:
    ctx = _live_intake_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_req12 = next(r for r in ctx.requirements if r.requirement_id == "REQ-12")
    old_req13 = next(r for r in ctx.requirements if r.requirement_id == "REQ-13")
    old_browse = next(r for r in ctx.requirements if r.requirement_id == "REQ-02")
    existing_ids = {r.requirement_id for r in ctx.requirements}

    resp = await run_m1_classification(
        AnalyzeRequest(
            project_id=ctx.project_id,
            project_name=ctx.name,
            client_name="Client",
            raw_text=(
                FEEDBACK_TEXT
                + " The system must define how long customer and order data is retained."
            ),
            existing_context=ctx,
        ),
        StubLLM(requirements=_live_followup_raw_requirements()),  # type: ignore[arg-type]
    )

    reqs = resp.project_context.requirements
    by_id = {r.requirement_id: r for r in reqs}
    assert existing_ids.issubset(by_id.keys())
    assert "REQ-16" not in by_id
    assert "REQ-17" not in by_id
    new_requirements = [r for r in reqs if r.requirement_id not in existing_ids]
    assert len(new_requirements) == 1
    assert new_requirements[0].title == "Data Retention Policy"
    assert new_requirements[0].state == "Missing"
    assert new_requirements[0].approval_status == "Pending"
    assert resp.extracted_count == 1

    assert by_id["REQ-12"].model_dump() == old_req12.model_dump()
    assert by_id["REQ-13"].model_dump() == old_req13.model_dump()
    browse = by_id["REQ-02"]
    assert browse.title == old_browse.title
    assert browse.description == old_browse.description
    assert browse.state == "Confirmed"
    assert browse.approval_status == "Approved"
    assert browse.source_quote == "Customers should be able to browse products."
    assert browse.additional_evidence == [
        "Customers must be able to browse products.",
        "The website must allow customers to browse products.",
    ]

    suppressed = [w for w in resp.warnings if "[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w]
    assert len(suppressed) == 4
    missing_suppressed = [
        w for w in suppressed if "existing Missing requirement was not regenerated" in w
    ]
    assert len(missing_suppressed) == 2
    assert any("REQ-12" in w for w in missing_suppressed)
    assert any("REQ-13" in w for w in missing_suppressed)
    assert sum("additional evidence recorded against REQ-02" in w for w in suppressed) == 2
    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump
    assert len(resp.project_context.snapshots) == 1


async def test_m4_does_not_regenerate_semantically_equivalent_missing_titles() -> None:
    ctx = _live_intake_context()
    old_req12 = next(r for r in ctx.requirements if r.requirement_id == "REQ-12")
    old_req13 = next(r for r in ctx.requirements if r.requirement_id == "REQ-13")
    changes = [
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "User Authentication and Account Management",
            "proposed_description": "User authentication and account management requirements are omitted.",
            "category": "role",
            "source_quote": "",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Hosting and Deployment Target",
            "proposed_description": "Hosting and deployment target details are omitted.",
            "category": "constraint",
            "source_quote": "",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Data Retention Policy",
            "proposed_description": "Data retention policy details are omitted.",
            "category": "constraint",
            "source_quote": "",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
    ]
    reply_text = "Please confirm the remaining gaps."

    resp = await run_m4_reconcile(
        ReconcileRequest(project_context=ctx, reply_text=reply_text),
        StubLLM(changes=changes),  # type: ignore[arg-type]
    )

    reqs_after = {r.requirement_id: r for r in resp.project_context.requirements}
    assert reqs_after["REQ-12"].model_dump() == old_req12.model_dump()
    assert reqs_after["REQ-13"].model_dump() == old_req13.model_dump()
    pending = resp.project_context.pending_diff
    assert pending is not None
    existing_ids = {r.requirement_id for r in ctx.requirements}
    added = [r for r in pending.proposed_requirements if r.requirement_id not in existing_ids]
    assert len(added) == 1
    assert added[0].title == "Data Retention Policy"
    assert resp.proposed_changes_count == 1
    suppressed = [w for w in resp.reply_quote_warnings if "[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w]
    missing_suppressed = [
        w for w in suppressed if "existing Missing requirement was not regenerated" in w
    ]
    assert len(missing_suppressed) == 2
    assert any("REQ-12" in w for w in missing_suppressed)
    assert any("REQ-13" in w for w in missing_suppressed)


async def test_m1_follow_up_extraction_suppresses_duplicates_missing_and_preserves_existing() -> None:
    ctx = _followup_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_decision_dump = ctx.decisions[0].model_dump()
    old_browse = next(r for r in ctx.requirements if r.requirement_id == "REQ-02")
    existing_ids = {r.requirement_id for r in ctx.requirements}

    raw_requirements = [
        {
            "requirement_id": "REQ-02",
            "title": "Browse Products",
            "description": "Customers should be able to browse products.",
            "category": "functional",
            "source_quote": "Customers must be able to browse products.",
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-03",
            "title": "Product Browsing",
            "description": "The website must allow customers to browse products.",
            "category": "functional",
            "source_quote": "The website must allow customers to browse products.",
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-04",
            "title": "Payment Gateway Integration",
            "description": "Payment gateway integration details are omitted.",
            "category": "constraint",
            "source_quote": "",
            "state": "Missing",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-05",
            "title": "User Authentication",
            "description": "User authentication details are omitted.",
            "category": "role",
            "source_quote": "",
            "state": "Missing",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-06",
            "title": "Hosting Infrastructure",
            "description": "Hosting infrastructure details are omitted.",
            "category": "constraint",
            "source_quote": "",
            "state": "Missing",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-07",
            "title": "Product Filtering",
            "description": "Customers must be able to filter products by category.",
            "category": "functional",
            "source_quote": "Customers must be able to filter products by category.",
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        },
    ]

    resp = await run_m1_classification(
        AnalyzeRequest(
            project_id=ctx.project_id,
            project_name=ctx.name,
            client_name="Client",
            raw_text=FEEDBACK_TEXT,
            existing_context=ctx,
        ),
        StubLLM(requirements=raw_requirements),  # type: ignore[arg-type]
    )

    reqs = resp.project_context.requirements
    by_id = {r.requirement_id: r for r in reqs}
    assert existing_ids.issubset(by_id.keys())
    new_requirements = [r for r in reqs if r.requirement_id not in existing_ids]
    assert len(new_requirements) == 1
    added = new_requirements[0]
    assert added.title == "Product Filtering"
    assert added.approval_status == "Pending"
    assert added.source_quote == "Customers must be able to filter products by category."
    assert added.quote_verified is True
    assert resp.extracted_count == 1

    browse = by_id["REQ-02"]
    assert browse.title == old_browse.title
    assert browse.description == old_browse.description
    assert browse.state == "Confirmed"
    assert browse.approval_status == "Approved"
    assert browse.version == old_browse.version
    assert browse.history == old_browse.history
    assert browse.source_quote == "Customers should be able to browse products."
    assert browse.additional_evidence == [
        "Customers must be able to browse products.",
        "The website must allow customers to browse products.",
    ]

    for rid in ("REQ-07", "REQ-08", "REQ-09"):
        existing_missing = next(r for r in ctx.requirements if r.requirement_id == rid)
        assert by_id[rid].state == "Missing"
        assert by_id[rid].approval_status == "Pending"
        assert by_id[rid].source_quote == ""
        assert by_id[rid].description == existing_missing.description

    suppressed = [w for w in resp.warnings if "[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w]
    assert len(suppressed) == 5
    assert sum("existing Missing requirement was not regenerated" in w for w in suppressed) == 3
    assert sum("additional evidence recorded against REQ-02" in w for w in suppressed) == 2

    assert resp.project_context.decisions[0].model_dump() == old_decision_dump
    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump
    assert len(resp.project_context.snapshots) == 1


PROJECT2_NOTES = (
    "Customers should be able to browse the product catalogue. "
    "The website must allow customers to register, sign in, and manage their accounts, including guest checkout. "
    "The system must define how long customer and order data is retained. "
    "The website should integrate a suitable online payment service to process customer transactions."
)


def _duplicate_test2_context() -> SharedProjectContext:
    requirements = [
        _req(
            "REQ-01",
            "Online shopping website",
            "Build an online shopping website deliverable.",
            "online shopping website",
            category="deliverable",
        ),
        _req(
            "REQ-02",
            "Customer product browsing",
            "Customers should be able to browse products by category.",
            "browse products",
        ),
        _req(
            "REQ-03",
            "Customer cart management",
            "Customers should be able to add items to a shopping cart.",
            "add items to cart",
        ),
        _req(
            "REQ-04",
            "Checkout process initiation",
            "Customers should be able to start checkout.",
            "checkout",
        ),
        _req(
            "REQ-05",
            "Secure payments integration",
            "Secure payments integration details are unclear.",
            "secure payments",
            state="Unclear",
            approval_status="Pending",
        ),
        _req(
            "REQ-06",
            "Fast delivery fulfillment",
            "Fast delivery fulfillment timeline is unclear.",
            "fast delivery",
            state="Unclear",
            approval_status="Pending",
        ),
        _req(
            "REQ-07",
            "Payment gateway provider selection",
            "Payment gateway provider selection details are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            category="constraint",
            verification_note="Omitted in original client text (Missing requirement); requires client confirmation.",
        ),
        _req(
            "REQ-08",
            "User account and guest checkout rules",
            "User account and guest checkout rules are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            category="role",
            verification_note="Omitted in original client text (Missing requirement); requires client confirmation.",
        ),
        _req(
            "REQ-09",
            "Admin order management and refund workflow",
            "Admin order management and refund workflow details are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            category="role",
            verification_note="Omitted in original client text (Missing requirement); requires client confirmation.",
        ),
        _req(
            "REQ-10",
            "Delivery regions and shipping rate calculation",
            "Delivery regions and shipping rate calculation details are omitted.",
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
        selected_option="Reading A (Category Browsing)",
        rationale="Initial browsing scope approved.",
        owner="Original Reviewer",
        timestamp="2026-01-01T00:00:00+00:00",
        priority_score=0.5,
        context_version=1,
    )
    snapshot = VersionSnapshot(
        version=1,
        trigger_action="M1_ANALYZE",
        summary="Initial requirement extraction snapshot",
        requirements=[r.model_copy(deep=True) for r in requirements],
        interpretations=[],
        decisions=[old_decision.model_copy(deep=True)],
        conflicts=[],
        bqs_score=70.0,
        assumption_unconfirmed_pct=40.0,
    )
    return SharedProjectContext(
        project_id="p-duplicate-test2",
        name="Duplicate Detection Test 2",
        version=1,
        raw_inputs=[RawClientInput(input_id="IN-01", text="Initial e-commerce requirements.")],
        requirements=requirements,
        decisions=[old_decision],
        snapshots=[snapshot],
    )


def _project2_raw_requirements() -> list[dict[str, Any]]:
    return [
        {
            "requirement_id": "REQ-01",
            "title": "Browse Products",
            "description": "The website must allow customers to browse the product catalogue.",
            "category": "functional",
            "source_quote": "Customers should be able to browse the product catalogue.",
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-02",
            "title": "User Registration and Account Management",
            "description": "The website must allow customers to register, sign in, and manage their accounts, including guest checkout.",
            "category": "role",
            "source_quote": "The website must allow customers to register, sign in, and manage their accounts, including guest checkout.",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-03",
            "title": "Data Retention Policy Definition",
            "description": "The system must define how long customer and order data is retained.",
            "category": "constraint",
            "source_quote": "The system must define how long customer and order data is retained.",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-04",
            "title": "Online Payment Service Integration",
            "description": "The website should integrate a suitable online payment service to process customer transactions.",
            "category": "functional",
            "source_quote": "The website should integrate a suitable online payment service to process customer transactions.",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-05",
            "title": "Admin Role and Order Management Workflow",
            "description": "Admin role and order management workflow details are omitted.",
            "category": "role",
            "source_quote": "",
            "state": "Missing",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-06",
            "title": "Hosting and Infrastructure Constraints",
            "description": "Hosting infrastructure constraints details are omitted.",
            "category": "constraint",
            "source_quote": "",
            "state": "Missing",
            "depends_on": [],
            "ambiguous_terms": [],
        },
    ]


async def test_m1_duplicate_test2_live_scenario_account_payment_admin_missing_and_new_retention() -> None:
    ctx = _duplicate_test2_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_decision_dump = ctx.decisions[0].model_dump()
    old_by_id = {r.requirement_id: r.model_dump() for r in ctx.requirements}
    existing_ids = set(old_by_id)

    resp = await run_m1_classification(
        AnalyzeRequest(
            project_id=ctx.project_id,
            project_name=ctx.name,
            client_name="Client",
            raw_text=PROJECT2_NOTES,
            existing_context=ctx,
        ),
        StubLLM(requirements=_project2_raw_requirements()),  # type: ignore[arg-type]
    )

    reqs = resp.project_context.requirements
    by_id = {r.requirement_id: r for r in reqs}
    assert existing_ids.issubset(by_id.keys())
    for suppressed_id in ("REQ-11", "REQ-12", "REQ-14", "REQ-15", "REQ-16"):
        assert suppressed_id not in by_id
    new_requirements = [r for r in reqs if r.requirement_id not in existing_ids]
    assert len(new_requirements) == 1
    retained = new_requirements[0]
    assert retained.requirement_id == "REQ-13"
    assert retained.title == "Data Retention Policy Definition"
    assert retained.approval_status == "Pending"
    assert retained.source_quote == "The system must define how long customer and order data is retained."
    assert retained.quote_verified is True
    assert resp.extracted_count == 1

    # Existing requirements keep IDs, quotes, state, approval and descriptions;
    # verified paraphrases become additional evidence on the matched requirement.
    req02 = by_id["REQ-02"]
    assert req02.source_quote == old_by_id["REQ-02"]["source_quote"]
    assert req02.state == "Confirmed"
    assert req02.approval_status == "Approved"
    assert req02.additional_evidence == [
        "Customers should be able to browse the product catalogue."
    ]

    req05 = by_id["REQ-05"]
    assert req05.title == old_by_id["REQ-05"]["title"]
    assert req05.description == old_by_id["REQ-05"]["description"]
    assert req05.source_quote == "secure payments"
    assert req05.state == "Unclear"
    assert req05.approval_status == "Pending"
    assert req05.additional_evidence == [
        "The website should integrate a suitable online payment service to process customer transactions."
    ]

    req07 = by_id["REQ-07"]
    assert req07.source_quote == ""
    assert req07.state == "Missing"
    assert req07.approval_status == "Pending"
    assert req07.additional_evidence == []

    req08 = by_id["REQ-08"]
    assert req08.title == old_by_id["REQ-08"]["title"]
    assert req08.description == old_by_id["REQ-08"]["description"]
    assert req08.source_quote == ""
    assert req08.state == "Missing"
    assert req08.approval_status == "Pending"
    assert req08.version == old_by_id["REQ-08"]["version"]
    assert req08.additional_evidence == [
        "The website must allow customers to register, sign in, and manage their accounts, including guest checkout."
    ]

    req09 = by_id["REQ-09"]
    assert req09.source_quote == ""
    assert req09.state == "Missing"
    assert req09.approval_status == "Pending"
    assert req09.additional_evidence == []

    req10 = by_id["REQ-10"]
    assert req10.source_quote == ""
    assert req10.state == "Missing"
    assert req10.approval_status == "Pending"

    duplicate_warnings = [
        w for w in resp.warnings if "[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w
    ]
    assert len(duplicate_warnings) == 4
    assert any("REQ-12" in w and "REQ-08" in w for w in duplicate_warnings)
    assert any("REQ-14" in w and "REQ-05" in w for w in duplicate_warnings)
    assert any("REQ-15" in w and "REQ-09" in w for w in duplicate_warnings)
    assert sum("existing Missing requirement was not regenerated" in w for w in duplicate_warnings) == 2
    assert sum("additional evidence recorded against REQ-05" in w for w in duplicate_warnings) == 1
    assert sum("additional evidence recorded against REQ-08" in w for w in duplicate_warnings) == 1
    assert sum("additional evidence recorded against REQ-02" in w for w in duplicate_warnings) == 1

    unrelated = [
        w for w in resp.warnings if "[UNRELATED_MISSING_REQUIREMENT_SUPPRESSED]" in w
    ]
    assert len(unrelated) == 1
    assert "REQ-16" in unrelated[0]
    assert "Hosting and Infrastructure Constraints" in unrelated[0]

    assert resp.project_context.decisions[0].model_dump() == old_decision_dump
    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump
    assert len(resp.project_context.snapshots) == 1


async def test_m4_duplicate_test2_live_scenario_account_payment_admin_and_new_retention() -> None:
    ctx = _duplicate_test2_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_decision_dump = ctx.decisions[0].model_dump()
    old_by_id = {r.requirement_id: r.model_dump() for r in ctx.requirements}
    existing_ids = set(old_by_id)
    changes = [
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "User Registration and Account Management",
            "proposed_description": "The website must allow customers to register, sign in, and manage their accounts, including guest checkout.",
            "category": "role",
            "source_quote": "The website must allow customers to register, sign in, and manage their accounts, including guest checkout.",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Online Payment Service Integration",
            "proposed_description": "The website should integrate a suitable online payment service to process customer transactions.",
            "category": "functional",
            "source_quote": "The website should integrate a suitable online payment service to process customer transactions.",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Admin Role and Order Management Workflow",
            "proposed_description": "Admin role and order management workflow details are omitted.",
            "category": "role",
            "source_quote": "",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Data Retention Policy Definition",
            "proposed_description": "The system must define how long customer and order data is retained.",
            "category": "constraint",
            "source_quote": "The system must define how long customer and order data is retained.",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
    ]

    resp = await run_m4_reconcile(
        ReconcileRequest(project_context=ctx, reply_text=PROJECT2_NOTES),
        StubLLM(changes=changes),  # type: ignore[arg-type]
    )

    reqs_after = {r.requirement_id: r for r in resp.project_context.requirements}
    assert existing_ids.issubset(reqs_after.keys())
    assert set(reqs_after.keys()) == existing_ids
    assert reqs_after["REQ-05"].additional_evidence == [
        "The website should integrate a suitable online payment service to process customer transactions."
    ]
    assert reqs_after["REQ-05"].source_quote == "secure payments"
    assert reqs_after["REQ-05"].state == "Unclear"
    assert reqs_after["REQ-05"].approval_status == "Pending"
    assert reqs_after["REQ-08"].additional_evidence == [
        "The website must allow customers to register, sign in, and manage their accounts, including guest checkout."
    ]
    assert reqs_after["REQ-08"].source_quote == ""
    assert reqs_after["REQ-08"].state == "Missing"
    assert reqs_after["REQ-08"].approval_status == "Pending"
    assert reqs_after["REQ-09"].model_dump() == old_by_id["REQ-09"]
    assert reqs_after["REQ-10"].model_dump() == old_by_id["REQ-10"]

    pending = resp.project_context.pending_diff
    assert pending is not None
    added = [r for r in pending.proposed_requirements if r.requirement_id not in existing_ids]
    assert len(added) == 1
    retained = added[0]
    assert retained.title == "Data Retention Policy Definition"
    assert retained.source_quote == "The system must define how long customer and order data is retained."
    assert retained.quote_verified is True
    assert retained.approval_status == "Pending"
    assert resp.proposed_changes_count == 1
    assert len([l for l in pending.lines if l.change_type == "added"]) == 1

    duplicate_warnings = [
        w for w in resp.reply_quote_warnings if "[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w
    ]
    assert len(duplicate_warnings) == 3
    assert any("REQ-08" in w and "additional evidence recorded against REQ-08" in w for w in duplicate_warnings)
    assert any("REQ-05" in w and "additional evidence recorded against REQ-05" in w for w in duplicate_warnings)
    assert any("REQ-09" in w and "existing Missing requirement was not regenerated" in w for w in duplicate_warnings)
    assert resp.project_context.decisions[0].model_dump() == old_decision_dump
    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump
    assert len(resp.project_context.snapshots) == 1


PROJECT3_NOTES = (
    "Customers should be able to browse the product catalogue. "
    "The website must allow customers to register, sign in, and manage their accounts, including guest checkout. "
    "The system must define how long customer and order data is retained. "
    "The website should integrate a suitable online payment service to process customer transactions. "
    "The website must support deployment on a cloud hosting platform."
)


def _duplicate_test3_context() -> SharedProjectContext:
    requirements = [
        _req(
            "REQ-01",
            "Online shopping website",
            "Build an online shopping website deliverable.",
            "online shopping website",
            category="deliverable",
        ),
        _req(
            "REQ-02",
            "Browse products",
            "Customers should be able to browse products.",
            "browse products",
        ),
        _req(
            "REQ-03",
            "Customer cart management",
            "Customers should be able to add items to a shopping cart.",
            "add items to cart",
        ),
        _req(
            "REQ-04",
            "Checkout process initiation",
            "Customers should be able to start checkout.",
            "checkout",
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
            "Fast delivery fulfillment",
            "Fast delivery fulfillment timeline is unclear.",
            "fast delivery",
            state="Unclear",
            approval_status="Pending",
        ),
        _req(
            "REQ-07",
            "Payment gateway integration",
            "Payment gateway integration details are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            category="constraint",
            verification_note="Omitted in original client text (Missing requirement); requires client confirmation.",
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
        _req(
            "REQ-10",
            "Delivery regions and shipping rate calculation",
            "Delivery regions and shipping rate calculation details are omitted.",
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
        rationale="Initial browsing scope approved.",
        owner="Original Reviewer",
        timestamp="2026-01-01T00:00:00+00:00",
        priority_score=0.5,
        context_version=1,
    )
    snapshot = VersionSnapshot(
        version=1,
        trigger_action="M1_ANALYZE",
        summary="Initial requirement extraction snapshot",
        requirements=[r.model_copy(deep=True) for r in requirements],
        interpretations=[],
        decisions=[old_decision.model_copy(deep=True)],
        conflicts=[],
        bqs_score=70.0,
        assumption_unconfirmed_pct=40.0,
    )
    return SharedProjectContext(
        project_id="p-duplicate-test3",
        name="Duplicate Detection Test 3",
        version=1,
        raw_inputs=[RawClientInput(input_id="IN-01", text="Initial e-commerce requirements.")],
        requirements=requirements,
        decisions=[old_decision],
        snapshots=[snapshot],
    )


def _project3_raw_requirements() -> list[dict[str, Any]]:
    return [
        {
            "requirement_id": "REQ-01",
            "title": "Browse Products",
            "description": "Customers should be able to browse the product catalogue.",
            "category": "functional",
            "source_quote": "Customers should be able to browse the product catalogue.",
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-02",
            "title": "User Registration and Sign In",
            "description": "Customers can register and sign in to their accounts.",
            "category": "role",
            "source_quote": "customers to register, sign in",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-03",
            "title": "Account Management",
            "description": "Customers can manage their accounts.",
            "category": "role",
            "source_quote": "manage their accounts",
            "state": "Unclear",
            "depends_on": ["REQ-02"],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-04",
            "title": "Guest Checkout",
            "description": "Customers can check out as guests.",
            "category": "functional",
            "source_quote": "including guest checkout",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-05",
            "title": "Data Retention Policy",
            "description": "Define how long customer and order data is retained.",
            "category": "constraint",
            "source_quote": "The system must define how long customer and order data is retained.",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-06",
            "title": "Online Payment Service Integration",
            "description": "The website should integrate a suitable online payment service to process customer transactions.",
            "category": "functional",
            "source_quote": "The website should integrate a suitable online payment service to process customer transactions.",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-07",
            "title": "Cloud Hosting Deployment",
            "description": "The website must support deployment on a cloud hosting platform.",
            "category": "constraint",
            "source_quote": "The website must support deployment on a cloud hosting platform.",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
    ]


def _assert_requirement_preserved(before: RequirementNode, after: RequirementNode) -> None:
    assert after.requirement_id == before.requirement_id
    assert after.title == before.title
    assert after.description == before.description
    assert after.source_quote == before.source_quote
    assert after.state == before.state
    assert after.approval_status == before.approval_status
    assert after.version == before.version
    assert after.history == before.history
    assert after.depends_on == before.depends_on


async def test_m1_duplicate_test3_live_scenario_split_account_and_cloud_hosting_suppressed() -> None:
    ctx = _duplicate_test3_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_decision_dump = ctx.decisions[0].model_dump()
    old_by_id = {r.requirement_id: r for r in ctx.requirements}
    existing_ids = set(old_by_id)

    resp = await run_m1_classification(
        AnalyzeRequest(
            project_id=ctx.project_id,
            project_name=ctx.name,
            client_name="Client",
            raw_text=PROJECT3_NOTES,
            existing_context=ctx,
        ),
        StubLLM(requirements=_project3_raw_requirements()),  # type: ignore[arg-type]
    )

    reqs = resp.project_context.requirements
    by_id = {r.requirement_id: r for r in reqs}
    assert existing_ids.issubset(by_id.keys())
    for suppressed_id in ("REQ-11", "REQ-12", "REQ-13", "REQ-14", "REQ-16", "REQ-17"):
        assert suppressed_id not in by_id
    new_requirements = [r for r in reqs if r.requirement_id not in existing_ids]
    assert len(new_requirements) == 1
    retained = new_requirements[0]
    assert retained.requirement_id == "REQ-15"
    assert retained.title == "Data Retention Policy"
    assert retained.approval_status == "Pending"
    assert retained.source_quote == "The system must define how long customer and order data is retained."
    assert retained.quote_verified is True
    assert resp.extracted_count == 1

    req08 = by_id["REQ-08"]
    _assert_requirement_preserved(old_by_id["REQ-08"], req08)
    assert req08.additional_evidence == [
        "customers to register, sign in",
        "manage their accounts",
        "including guest checkout",
    ]

    req02 = by_id["REQ-02"]
    _assert_requirement_preserved(old_by_id["REQ-02"], req02)
    assert req02.additional_evidence == [
        "Customers should be able to browse the product catalogue."
    ]

    req05 = by_id["REQ-05"]
    _assert_requirement_preserved(old_by_id["REQ-05"], req05)
    assert req05.additional_evidence == []

    req09 = by_id["REQ-09"]
    _assert_requirement_preserved(old_by_id["REQ-09"], req09)
    assert req09.additional_evidence == [
        "The website must support deployment on a cloud hosting platform."
    ]

    req07 = by_id["REQ-07"]
    _assert_requirement_preserved(old_by_id["REQ-07"], req07)
    assert req07.additional_evidence == [
        "The website should integrate a suitable online payment service to process customer transactions."
    ]
    _assert_requirement_preserved(old_by_id["REQ-04"], by_id["REQ-04"])
    assert by_id["REQ-04"].depends_on == ["REQ-03"]
    assert by_id["REQ-02"].depends_on == []
    assert all(
        "REQ-02" not in r.depends_on
        for r in reqs
        if r.requirement_id not in existing_ids
    )

    payment_candidate = RequirementNode(
        requirement_id="REQ-16",
        title="Online Payment Service Integration",
        description="The website should integrate a suitable online payment service to process customer transactions.",
        source_quote="The website should integrate a suitable online payment service to process customer transactions.",
        state="Unclear",
        approval_status="Pending",
        quote_verified=True,
    )
    assert compare_requirements(payment_candidate, by_id["REQ-05"]) is not None
    assert compare_requirements(payment_candidate, by_id["REQ-07"]) is not None

    duplicate_warnings = [
        w for w in resp.warnings if "[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w
    ]
    assert len(duplicate_warnings) == 6
    assert any("REQ-12" in w and "REQ-08" in w for w in duplicate_warnings)
    assert any("REQ-13" in w and "REQ-08" in w for w in duplicate_warnings)
    assert any("REQ-14" in w and "REQ-08" in w for w in duplicate_warnings)
    assert any("REQ-17" in w and "REQ-09" in w for w in duplicate_warnings)
    assert sum("additional evidence recorded against REQ-08" in w for w in duplicate_warnings) == 3
    assert sum("existing Missing requirement was not regenerated" in w for w in duplicate_warnings) == 5

    assert resp.project_context.decisions[0].model_dump() == old_decision_dump
    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump
    assert len(resp.project_context.snapshots) == 1


async def test_m4_duplicate_test3_live_scenario_split_account_and_cloud_hosting_suppressed() -> None:
    ctx = _duplicate_test3_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_decision_dump = ctx.decisions[0].model_dump()
    old_by_id = {r.requirement_id: r for r in ctx.requirements}
    existing_ids = set(old_by_id)
    changes = [
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Browse Products",
            "proposed_description": "Customers should be able to browse the product catalogue.",
            "category": "functional",
            "source_quote": "Customers should be able to browse the product catalogue.",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "User Registration and Sign In",
            "proposed_description": "Customers can register and sign in to their accounts.",
            "category": "role",
            "source_quote": "customers to register, sign in",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Account Management",
            "proposed_description": "Customers can manage their accounts.",
            "category": "role",
            "source_quote": "manage their accounts",
            "depends_on": ["REQ-02"],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Guest Checkout",
            "proposed_description": "Customers can check out as guests.",
            "category": "functional",
            "source_quote": "including guest checkout",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Data Retention Policy",
            "proposed_description": "Define how long customer and order data is retained.",
            "category": "constraint",
            "source_quote": "The system must define how long customer and order data is retained.",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Online Payment Service Integration",
            "proposed_description": "The website should integrate a suitable online payment service to process customer transactions.",
            "category": "functional",
            "source_quote": "The website should integrate a suitable online payment service to process customer transactions.",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "addition",
            "target_requirement_id": None,
            "title": "Cloud Hosting Deployment",
            "proposed_description": "The website must support deployment on a cloud hosting platform.",
            "category": "constraint",
            "source_quote": "The website must support deployment on a cloud hosting platform.",
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
    ]

    resp = await run_m4_reconcile(
        ReconcileRequest(project_context=ctx, reply_text=PROJECT3_NOTES),
        StubLLM(changes=changes),  # type: ignore[arg-type]
    )

    reqs_after = {r.requirement_id: r for r in resp.project_context.requirements}
    assert set(reqs_after.keys()) == existing_ids
    _assert_requirement_preserved(old_by_id["REQ-02"], reqs_after["REQ-02"])
    assert reqs_after["REQ-02"].additional_evidence == [
        "Customers should be able to browse the product catalogue."
    ]
    _assert_requirement_preserved(old_by_id["REQ-05"], reqs_after["REQ-05"])
    assert reqs_after["REQ-05"].additional_evidence == []
    _assert_requirement_preserved(old_by_id["REQ-07"], reqs_after["REQ-07"])
    assert reqs_after["REQ-07"].additional_evidence == [
        "The website should integrate a suitable online payment service to process customer transactions."
    ]
    _assert_requirement_preserved(old_by_id["REQ-08"], reqs_after["REQ-08"])
    assert reqs_after["REQ-08"].additional_evidence == [
        "customers to register, sign in",
        "manage their accounts",
        "including guest checkout",
    ]
    _assert_requirement_preserved(old_by_id["REQ-09"], reqs_after["REQ-09"])
    assert reqs_after["REQ-09"].additional_evidence == [
        "The website must support deployment on a cloud hosting platform."
    ]

    pending = resp.project_context.pending_diff
    assert pending is not None
    added = [r for r in pending.proposed_requirements if r.requirement_id not in existing_ids]
    assert len(added) == 1
    assert added[0].requirement_id == "REQ-11"
    assert added[0].title == "Data Retention Policy"
    assert added[0].approval_status == "Pending"
    assert added[0].source_quote == "The system must define how long customer and order data is retained."
    assert added[0].depends_on == []
    assert resp.proposed_changes_count == 1

    duplicate_warnings = [
        w for w in resp.reply_quote_warnings if "[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w
    ]
    assert len(duplicate_warnings) == 6
    assert sum("additional evidence recorded against REQ-08" in w for w in duplicate_warnings) == 3
    assert any("REQ-09" in w and "additional evidence recorded against REQ-09" in w for w in duplicate_warnings)
    assert any("REQ-07" in w and "additional evidence recorded against REQ-07" in w for w in duplicate_warnings)
    assert sum("existing Missing requirement was not regenerated" in w for w in duplicate_warnings) == 5
    assert resp.project_context.decisions[0].model_dump() == old_decision_dump
    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump
    assert len(resp.project_context.snapshots) == 1


async def test_m1_remaps_dependencies_when_llm_ids_collide_with_existing_project() -> None:
    ctx = SharedProjectContext(
        project_id="p-id-remap",
        name="Dependency Remap Test",
        version=1,
        requirements=[
            _req(
                "REQ-02",
                "Browse products",
                "Customers should be able to browse products.",
                "browse products",
            ),
            _req(
                "REQ-05",
                "Secure payments",
                "Secure payments integration details are unclear.",
                "secure payments",
                state="Unclear",
                approval_status="Pending",
            ),
        ],
    )
    raw_requirements = [
        {
            "requirement_id": "REQ-02",
            "title": "Loyalty Rewards Program",
            "description": "Enroll customers in a loyalty rewards program.",
            "category": "functional",
            "source_quote": "loyalty rewards",
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-05",
            "title": "Loyalty Redemption Rules",
            "description": "Allow customers to redeem loyalty points.",
            "category": "functional",
            "source_quote": "loyalty redemption",
            "state": "Confirmed",
            "depends_on": ["REQ-02"],
            "ambiguous_terms": [],
        },
    ]
    before = {r.requirement_id: r.model_dump() for r in ctx.requirements}

    resp = await run_m1_classification(
        AnalyzeRequest(
            project_id=ctx.project_id,
            project_name=ctx.name,
            client_name="Client",
            raw_text="Support loyalty rewards and loyalty redemption for customers.",
            existing_context=ctx,
        ),
        StubLLM(requirements=raw_requirements),  # type: ignore[arg-type]
    )
    by_id = {r.requirement_id: r for r in resp.project_context.requirements}
    assert by_id["REQ-02"].model_dump() == before["REQ-02"]
    assert by_id["REQ-05"].model_dump() == before["REQ-05"]
    assert by_id["REQ-03"].title == "Loyalty Rewards Program"
    assert by_id["REQ-04"].title == "Loyalty Redemption Rules"
    assert by_id["REQ-04"].depends_on == ["REQ-03"]
    assert by_id["REQ-04"].depends_on != ["REQ-02"]
    assert resp.extracted_count == 2


def _duplicate_test4_context() -> SharedProjectContext:
    requirements = [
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
            "Fast delivery fulfillment timeline is unclear.",
            "fast delivery",
            state="Unclear",
            approval_status="Pending",
        ),
    ]
    old_decision = DecisionRecord(
        decision_id="DEC-001",
        requirement_id="REQ-02",
        alternatives=["Reading A", "Reading B"],
        evaluation_results=[],
        selected_option="Reading A (Standard Browsing)",
        rationale="Initial browsing scope.",
        owner="Original Reviewer",
        timestamp="2026-01-01T00:00:00+00:00",
        priority_score=0.5,
        context_version=1,
    )
    snapshot = VersionSnapshot(
        version=1,
        trigger_action="M1_ANALYZE",
        summary="Initial requirement extraction snapshot",
        requirements=[r.model_copy(deep=True) for r in requirements],
        interpretations=[],
        decisions=[old_decision.model_copy(deep=True)],
        conflicts=[],
        bqs_score=70.0,
        assumption_unconfirmed_pct=50.0,
    )
    return SharedProjectContext(
        project_id="p-duplicate-test4",
        name="Duplicate Detection Test 4",
        version=1,
        raw_inputs=[RawClientInput(input_id="IN-01", text="Initial e-commerce requirements.")],
        requirements=requirements,
        decisions=[old_decision],
        snapshots=[snapshot],
    )


def _project4_raw_requirements() -> list[dict[str, Any]]:
    return [
        {
            "requirement_id": "REQ-01",
            "title": "Browse Products",
            "description": "Customers should be able to browse the product catalogue.",
            "category": "functional",
            "source_quote": "Customers should be able to browse the product catalogue.",
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-02",
            "title": "User Registration and Sign In",
            "description": "Customers can register, sign in, and manage their accounts, including guest checkout.",
            "category": "role",
            "source_quote": "The website must allow customers to register, sign in, and manage their accounts, including guest checkout.",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-03",
            "title": "Account Management",
            "description": "Customers can manage their accounts.",
            "category": "role",
            "source_quote": "manage their accounts",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-04",
            "title": "Data Retention Policy",
            "description": "Define how long customer and order data is retained.",
            "category": "constraint",
            "source_quote": "The system must define how long customer and order data is retained.",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-05",
            "title": "Online Payment Service Integration",
            "description": "The website should integrate a suitable online payment service to process customer transactions.",
            "category": "functional",
            "source_quote": "The website should integrate a suitable online payment service to process customer transactions.",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-06",
            "title": "Cloud Hosting Deployment",
            "description": "The website must support deployment on a cloud hosting platform.",
            "category": "constraint",
            "source_quote": "The website must support deployment on a cloud hosting platform.",
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "requirement_id": "REQ-07",
            "title": "Administrator Role and Permissions",
            "description": "Administrator roles and permissions for account and order management are omitted.",
            "category": "role",
            "source_quote": "",
            "state": "Missing",
            "depends_on": [],
            "ambiguous_terms": [],
        },
    ]


async def test_m1_duplicate_test4_live_scenario_account_new_payment_suppressed_cloud_accepted() -> None:
    ctx = _duplicate_test4_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_decision_dump = ctx.decisions[0].model_dump()
    old_by_id = {r.requirement_id: r for r in ctx.requirements}
    existing_ids = set(old_by_id)

    resp = await run_m1_classification(
        AnalyzeRequest(
            project_id=ctx.project_id,
            project_name=ctx.name,
            client_name="Client",
            raw_text=PROJECT3_NOTES,
            existing_context=ctx,
        ),
        StubLLM(requirements=_project4_raw_requirements()),  # type: ignore[arg-type]
    )

    reqs = resp.project_context.requirements
    by_id = {r.requirement_id: r for r in reqs}
    assert existing_ids.issubset(by_id.keys())
    for suppressed_id in ("REQ-07", "REQ-09", "REQ-11", "REQ-13"):
        assert suppressed_id not in by_id
    new_requirements = {
        r.requirement_id: r for r in reqs if r.requirement_id not in existing_ids
    }
    assert set(new_requirements) == {"REQ-08", "REQ-10", "REQ-12"}
    assert resp.extracted_count == 3

    account_req = new_requirements["REQ-08"]
    assert account_req.title == "User Registration and Sign In"
    assert account_req.approval_status == "Pending"
    assert account_req.state == "Unclear"
    assert account_req.quote_verified is True
    assert account_req.source_quote == (
        "The website must allow customers to register, sign in, and manage their accounts, including guest checkout."
    )
    assert account_req.additional_evidence == ["manage their accounts"]
    assert account_req.depends_on == []

    retention_req = new_requirements["REQ-10"]
    assert retention_req.title == "Data Retention Policy"
    assert retention_req.approval_status == "Pending"
    assert retention_req.quote_verified is True
    assert retention_req.source_quote == "The system must define how long customer and order data is retained."
    assert retention_req.depends_on == []

    cloud_req = new_requirements["REQ-12"]
    assert cloud_req.title == "Cloud Hosting Deployment"
    assert cloud_req.approval_status == "Pending"
    assert cloud_req.quote_verified is True
    assert cloud_req.source_quote == "The website must support deployment on a cloud hosting platform."
    assert cloud_req.depends_on == []

    for rid in ("REQ-01", "REQ-02", "REQ-03", "REQ-04", "REQ-05", "REQ-06"):
        _assert_requirement_preserved(old_by_id[rid], by_id[rid])

    assert by_id["REQ-02"].additional_evidence == [
        "Customers should be able to browse the product catalogue."
    ]
    assert by_id["REQ-04"].additional_evidence == []
    assert by_id["REQ-05"].additional_evidence == [
        "The website should integrate a suitable online payment service to process customer transactions."
    ]
    assert by_id["REQ-05"].source_quote == "secure payments"
    assert by_id["REQ-05"].state == "Unclear"
    assert by_id["REQ-05"].approval_status == "Pending"
    assert by_id["REQ-06"].additional_evidence == []
    assert by_id["REQ-04"].depends_on == ["REQ-03"]

    payment_candidate = RequirementNode(
        requirement_id="REQ-11",
        title="Online Payment Service Integration",
        description="The website should integrate a suitable online payment service to process customer transactions.",
        source_quote="The website should integrate a suitable online payment service to process customer transactions.",
        state="Unclear",
        approval_status="Pending",
        quote_verified=True,
    )
    assert compare_requirements(payment_candidate, by_id["REQ-05"]) is not None

    duplicate_warnings = [
        w for w in resp.warnings if "[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w
    ]
    assert len(duplicate_warnings) == 3
    assert any("REQ-07" in w and "REQ-02" in w for w in duplicate_warnings)
    assert any("REQ-09" in w and "REQ-08" in w for w in duplicate_warnings)
    assert any("REQ-11" in w and "REQ-05" in w for w in duplicate_warnings)
    assert any("additional evidence recorded against REQ-02" in w for w in duplicate_warnings)
    assert any("additional evidence recorded against REQ-08" in w for w in duplicate_warnings)
    assert any("additional evidence recorded against REQ-05" in w for w in duplicate_warnings)
    assert not any("REQ-04" in w for w in duplicate_warnings)

    unrelated = [
        w for w in resp.warnings if "[UNRELATED_MISSING_REQUIREMENT_SUPPRESSED]" in w
    ]
    assert len(unrelated) == 1
    assert "REQ-13" in unrelated[0]
    assert "Administrator Role and Permissions" in unrelated[0]

    assert resp.project_context.decisions[0].model_dump() == old_decision_dump
    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump
    assert len(resp.project_context.snapshots) == 1
