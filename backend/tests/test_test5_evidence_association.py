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
from app.services.requirement_integrity import (
    compare_requirements,
    find_suppressing_overlap,
)


TEST5_FOLLOWUP_TEXT = (
    "The website must allow customers to register, sign in, and manage their accounts, "
    "including guest checkout.\n\n"
    "The system must define how long customer and order data is retained.\n\n"
    "The website should integrate a suitable online payment service to process customer transactions.\n\n"
    "The website must support deployment on a cloud hosting platform."
)
REGISTER_QUOTE = "customers to register, sign in"
ACCOUNT_MANAGEMENT_QUOTE = "manage their accounts"
GUEST_CHECKOUT_QUOTE = "including guest checkout"
PAYMENT_QUOTE = (
    "The website should integrate a suitable online payment service to process customer transactions."
)
RETENTION_QUOTE = "The system must define how long customer and order data is retained."
CLOUD_QUOTE = "The website must support deployment on a cloud hosting platform."


def _req(
    requirement_id: str,
    title: str,
    description: str,
    source_quote: str = "",
    *,
    state: str = "Confirmed",
    approval_status: str = "Approved",
    quote_verified: bool = True,
    category: str = "functional",
    depends_on: list[str] | None = None,
    history: list[RequirementRevision] | None = None,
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
        version=1,
        history=history or [],
        quote_verified=quote_verified,
        review_flagged=not quote_verified,
        verification_note=(
            "Omitted in original client text (Missing requirement); requires client confirmation."
            if state == "Missing"
            else None
        ),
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


def _test5_context() -> SharedProjectContext:
    req02_history = [
        RequirementRevision(
            version=1,
            title="Browse products",
            description="Customers should be able to browse the product catalogue.",
            state="Confirmed",
            approval_status="Approved",
            source_quote="browse products",
            quote_verified=True,
            change_reason="Initial human approval",
        )
    ]
    requirements = [
        _req(
            "REQ-01",
            "Online shopping website",
            "Build an online shopping website deliverable.",
            "online shopping website",
            approval_status="Pending",
            category="deliverable",
        ),
        _req(
            "REQ-02",
            "Browse products",
            "Customers should be able to browse the product catalogue.",
            "browse products",
            history=req02_history,
        ),
        _req(
            "REQ-03",
            "Cart management",
            "Customers should be able to add items to a shopping cart.",
            "add items to cart",
            approval_status="Pending",
        ),
        _req(
            "REQ-04",
            "Checkout initiation",
            "Customers should be able to start checkout.",
            "checkout",
            approval_status="Pending",
        ),
        _req(
            "REQ-05",
            "Secure Payments",
            "Secure payments integration details are unclear for customer account and guest checkout handling.",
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
        _req(
            "REQ-08",
            "Guest vs account login rules",
            "Guest and account login rules are omitted.",
            "",
            state="Missing",
            approval_status="Pending",
            quote_verified=False,
            category="role",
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
        project_id="p-test5-fresh",
        name="Duplicate Detection Test 5 - Fresh",
        version=1,
        raw_inputs=[
            RawClientInput(input_id="IN-01", text="Initial e-commerce requirements.")
        ],
        requirements=requirements,
        decisions=[old_decision],
        snapshots=[snapshot],
    )


def _followup_raw_requirements() -> list[dict[str, Any]]:
    return [
        {
            "title": "User Registration and Sign In",
            "description": "Customers can register and sign in to their accounts.",
            "category": "role",
            "source_quote": REGISTER_QUOTE,
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "title": "Account Management",
            "description": "Customers can manage their accounts.",
            "category": "role",
            "source_quote": ACCOUNT_MANAGEMENT_QUOTE,
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "title": "Guest Checkout",
            "description": "Customers can check out as guests during checkout.",
            "category": "functional",
            "source_quote": GUEST_CHECKOUT_QUOTE,
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "title": "Online Payment Service Integration",
            "description": PAYMENT_QUOTE,
            "category": "functional",
            "source_quote": PAYMENT_QUOTE,
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "title": "Data Retention Policy",
            "description": RETENTION_QUOTE,
            "category": "constraint",
            "source_quote": RETENTION_QUOTE,
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
        {
            "title": "Cloud Hosting Deployment",
            "description": CLOUD_QUOTE,
            "category": "constraint",
            "source_quote": CLOUD_QUOTE,
            "state": "Unclear",
            "depends_on": [],
            "ambiguous_terms": [],
        },
    ]


def _addition_change(title: str, description: str, quote: str, category: str = "functional") -> dict[str, Any]:
    return {
        "change_kind": "addition",
        "target_requirement_id": None,
        "title": title,
        "proposed_description": description,
        "category": category,
        "source_quote": quote,
        "depends_on": [],
        "conflict_explanation": "",
        "proposed_resolution": "",
    }


def _preserved_core_fields(req: RequirementNode) -> dict[str, Any]:
    return {
        "requirement_id": req.requirement_id,
        "title": req.title,
        "description": req.description,
        "source_quote": req.source_quote,
        "source_input_id": req.source_input_id,
        "state": req.state,
        "approval_status": req.approval_status,
        "depends_on": req.depends_on,
        "version": req.version,
        "history": [rev.model_dump() for rev in req.history],
        "quote_verified": req.quote_verified,
    }


async def test_m1_followup_test5_associates_evidence_with_correct_requirements() -> None:
    ctx = _test5_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_decision_dump = ctx.decisions[0].model_dump()
    old_by_id = {r.requirement_id: r for r in ctx.requirements}
    old_preserved = {rid: _preserved_core_fields(req) for rid, req in old_by_id.items()}
    existing_ids = set(old_by_id)

    resp = await run_m1_classification(
        AnalyzeRequest(
            project_id=ctx.project_id,
            project_name=ctx.name,
            client_name=ctx.client_name,
            raw_text=TEST5_FOLLOWUP_TEXT,
            existing_context=ctx,
        ),
        StubLLM(requirements=_followup_raw_requirements()),  # type: ignore[arg-type]
    )

    reqs = resp.project_context.requirements
    by_id = {r.requirement_id: r for r in reqs}
    assert existing_ids.issubset(by_id.keys())

    new_requirements = [r for r in reqs if r.requirement_id not in existing_ids]
    assert len(new_requirements) == 2
    new_by_title = {r.title: r for r in new_requirements}
    assert set(new_by_title) == {"Data Retention Policy", "Cloud Hosting Deployment"}
    retention = new_by_title["Data Retention Policy"]
    cloud = new_by_title["Cloud Hosting Deployment"]
    assert retention.source_quote == RETENTION_QUOTE
    assert retention.quote_verified is True
    assert retention.approval_status == "Pending"
    assert cloud.source_quote == CLOUD_QUOTE
    assert cloud.quote_verified is True
    assert cloud.approval_status == "Pending"

    req05 = by_id["REQ-05"]
    assert req05.additional_evidence == [PAYMENT_QUOTE]
    assert REGISTER_QUOTE not in req05.additional_evidence
    assert ACCOUNT_MANAGEMENT_QUOTE not in req05.additional_evidence
    assert GUEST_CHECKOUT_QUOTE not in req05.additional_evidence

    req08 = by_id["REQ-08"]
    assert req08.additional_evidence == [
        REGISTER_QUOTE,
        ACCOUNT_MANAGEMENT_QUOTE,
        GUEST_CHECKOUT_QUOTE,
    ]
    assert PAYMENT_QUOTE not in req08.additional_evidence
    assert "register" in req08.additional_evidence[0]
    assert "sign in" in req08.additional_evidence[0]
    assert "accounts" in req08.additional_evidence[1]
    assert "guest checkout" in req08.additional_evidence[2]

    for rid, old_req in old_by_id.items():
        assert _preserved_core_fields(by_id[rid]) == old_preserved[rid]
    assert by_id["REQ-08"].source_quote == ""
    assert by_id["REQ-08"].description == old_by_id["REQ-08"].description
    assert by_id["REQ-08"].state == "Missing"

    duplicate_warnings = [
        w for w in resp.warnings if "[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w
    ]
    assert len(duplicate_warnings) == 4
    assert sum("additional evidence recorded against REQ-08" in w for w in duplicate_warnings) == 3
    assert sum("additional evidence recorded against REQ-05" in w for w in duplicate_warnings) == 1

    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump
    assert len(resp.project_context.snapshots) == 1
    assert resp.project_context.decisions[0].model_dump() == old_decision_dump


async def test_m1_followup_product_catalogue_matches_req02_duplicate() -> None:
    ctx = _test5_context()
    old_req02 = next(r for r in ctx.requirements if r.requirement_id == "REQ-02")
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    quote = "Customers should be able to browse the product catalogue."
    resp = await run_m1_classification(
        AnalyzeRequest(
            project_id=ctx.project_id,
            project_name=ctx.name,
            client_name=ctx.client_name,
            raw_text=quote,
            existing_context=ctx,
        ),
        StubLLM(
            requirements=[
                {
                    "title": "Product Catalog Browsing",
                    "description": "Customers should browse the product catalogue.",
                    "category": "functional",
                    "source_quote": quote,
                    "state": "Confirmed",
                    "depends_on": [],
                    "ambiguous_terms": [],
                }
            ]
        ),  # type: ignore[arg-type]
    )

    by_id = {r.requirement_id: r for r in resp.project_context.requirements}
    assert set(by_id) == {r.requirement_id for r in ctx.requirements}
    req02 = by_id["REQ-02"]
    assert _preserved_core_fields(req02) == _preserved_core_fields(old_req02)
    assert req02.additional_evidence == [quote]
    assert any("[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w and "REQ-02" in w for w in resp.warnings)
    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump


async def test_m4_additions_test5_associations_and_new_staged_requirements() -> None:
    ctx = _test5_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_decision_dump = ctx.decisions[0].model_dump()
    old_by_id = {r.requirement_id: r for r in ctx.requirements}
    old_preserved = {rid: _preserved_core_fields(req) for rid, req in old_by_id.items()}
    existing_ids = set(old_by_id)

    changes = [
        _addition_change(
            "User Registration and Sign In",
            "Customers can register and sign in to their accounts.",
            REGISTER_QUOTE,
        ),
        _addition_change(
            "Account Management",
            "Customers can manage their accounts.",
            ACCOUNT_MANAGEMENT_QUOTE,
        ),
        _addition_change(
            "Guest Checkout",
            "Customers can check out as guests during checkout.",
            GUEST_CHECKOUT_QUOTE,
        ),
        _addition_change(
            "Online Payment Service Integration",
            PAYMENT_QUOTE,
            PAYMENT_QUOTE,
        ),
        _addition_change(
            "Data Retention Policy",
            RETENTION_QUOTE,
            RETENTION_QUOTE,
            category="constraint",
        ),
        _addition_change(
            "Cloud Hosting Deployment",
            CLOUD_QUOTE,
            CLOUD_QUOTE,
            category="constraint",
        ),
    ]
    resp = await run_m4_reconcile(
        ReconcileRequest(project_context=ctx, reply_text=TEST5_FOLLOWUP_TEXT),
        StubLLM(changes=changes),  # type: ignore[arg-type]
    )

    reqs = {r.requirement_id: r for r in resp.project_context.requirements}
    assert set(reqs) == existing_ids
    assert reqs["REQ-05"].additional_evidence == [PAYMENT_QUOTE]
    assert reqs["REQ-08"].additional_evidence == [
        REGISTER_QUOTE,
        ACCOUNT_MANAGEMENT_QUOTE,
        GUEST_CHECKOUT_QUOTE,
    ]
    for rid, old_req in old_by_id.items():
        assert reqs[rid].model_dump() == old_req.model_dump() or (
            _preserved_core_fields(reqs[rid]) == old_preserved[rid]
        )
    assert reqs["REQ-08"].state == "Missing"
    assert reqs["REQ-08"].source_quote == ""
    assert reqs["REQ-08"].description == old_by_id["REQ-08"].description
    assert reqs["REQ-05"].description == old_by_id["REQ-05"].description
    assert reqs["REQ-05"].source_quote == "secure payments"

    pending = resp.project_context.pending_diff
    assert pending is not None
    added = [r for r in pending.proposed_requirements if r.requirement_id not in existing_ids]
    assert len(added) == 2
    assert {r.title for r in added} == {"Data Retention Policy", "Cloud Hosting Deployment"}
    assert all(r.approval_status == "Pending" for r in added)
    assert all(r.quote_verified for r in added)
    assert not any(
        l.change_type == "added" and l.title in {
            "User Registration and Sign In",
            "Account Management",
            "Guest Checkout",
            "Online Payment Service Integration",
        }
        for l in pending.lines
    )
    assert resp.project_context.decisions == ctx.decisions
    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump
    assert len(resp.project_context.snapshots) == 1
    assert resp.project_context.decisions[0].model_dump() == old_decision_dump


async def test_m4_mistargeted_modifications_reroute_by_verified_quote() -> None:
    ctx = _test5_context()
    old_snapshot_dump = ctx.snapshots[0].model_dump()
    old_decision_dump = ctx.decisions[0].model_dump()
    old_by_id = {r.requirement_id: r for r in ctx.requirements}
    existing_ids = set(old_by_id)
    changes = [
        {
            "change_kind": "modification",
            "target_requirement_id": "REQ-05",
            "title": "Secure Payments",
            "proposed_description": "Customers can register and sign in to their accounts.",
            "category": "role",
            "source_quote": REGISTER_QUOTE,
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "modification",
            "target_requirement_id": "REQ-05",
            "title": "Secure Payments",
            "proposed_description": "Customers can manage their accounts.",
            "category": "role",
            "source_quote": ACCOUNT_MANAGEMENT_QUOTE,
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "modification",
            "target_requirement_id": "REQ-05",
            "title": "Secure Payments",
            "proposed_description": "Customers can check out as guests during checkout.",
            "category": "functional",
            "source_quote": GUEST_CHECKOUT_QUOTE,
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        {
            "change_kind": "modification",
            "target_requirement_id": "REQ-05",
            "title": "Secure Payments",
            "proposed_description": PAYMENT_QUOTE,
            "category": "functional",
            "source_quote": PAYMENT_QUOTE,
            "depends_on": [],
            "conflict_explanation": "",
            "proposed_resolution": "",
        },
        _addition_change(
            "Data Retention Policy",
            RETENTION_QUOTE,
            RETENTION_QUOTE,
            category="constraint",
        ),
        _addition_change(
            "Cloud Hosting Deployment",
            CLOUD_QUOTE,
            CLOUD_QUOTE,
            category="constraint",
        ),
    ]
    resp = await run_m4_reconcile(
        ReconcileRequest(project_context=ctx, reply_text=TEST5_FOLLOWUP_TEXT),
        StubLLM(changes=changes),  # type: ignore[arg-type]
    )

    reqs = {r.requirement_id: r for r in resp.project_context.requirements}
    assert set(reqs) == existing_ids
    req05 = reqs["REQ-05"]
    assert req05.additional_evidence == [PAYMENT_QUOTE]
    assert REGISTER_QUOTE not in req05.additional_evidence
    assert ACCOUNT_MANAGEMENT_QUOTE not in req05.additional_evidence
    assert GUEST_CHECKOUT_QUOTE not in req05.additional_evidence
    assert req05.source_quote == "secure payments"
    assert req05.description == old_by_id["REQ-05"].description

    req08 = reqs["REQ-08"]
    assert req08.additional_evidence == [
        REGISTER_QUOTE,
        ACCOUNT_MANAGEMENT_QUOTE,
        GUEST_CHECKOUT_QUOTE,
    ]
    assert PAYMENT_QUOTE not in req08.additional_evidence
    assert req08.state == "Missing"
    assert req08.source_quote == ""
    assert req08.description == old_by_id["REQ-08"].description
    assert req08.title == old_by_id["REQ-08"].title

    reassigned = [
        w for w in resp.reply_quote_warnings if "[MIS_TARGETED_UPDATE_REASSIGNED]" in w
    ]
    assert len(reassigned) == 3
    assert any("REQ-08" in w for w in reassigned)
    assert not any("[UNVERIFIED_TARGET_UPDATE]" in w for w in resp.reply_quote_warnings)

    pending = resp.project_context.pending_diff
    assert pending is not None
    added = [r for r in pending.proposed_requirements if r.requirement_id not in existing_ids]
    assert len(added) == 2
    assert {r.title for r in added} == {"Data Retention Policy", "Cloud Hosting Deployment"}
    assert resp.project_context.snapshots[0].model_dump() == old_snapshot_dump
    assert len(resp.project_context.snapshots) == 1
    assert resp.project_context.decisions[0].model_dump() == old_decision_dump


def test_broad_overlap_with_different_primary_meanings_is_not_matched() -> None:
    payment_req = _req(
        "REQ-05",
        "Secure Payments",
        "Secure payments integration details are unclear for customer account and guest checkout handling.",
        "secure payments",
        state="Unclear",
        approval_status="Pending",
    )
    account_req = _req(
        "REQ-08",
        "Guest vs account login rules",
        "Guest and account login rules are omitted.",
        "",
        state="Missing",
        approval_status="Pending",
        quote_verified=False,
        category="role",
    )
    account_candidate = RequirementNode(
        requirement_id="REQ-90",
        title="User Registration and Sign In",
        description=TEST5_FOLLOWUP_TEXT.splitlines()[0],
        category="role",
        source_quote=TEST5_FOLLOWUP_TEXT.splitlines()[0],
        source_input_id="IN-02",
        state="Unclear",
        approval_status="Pending",
        quote_verified=True,
        review_flagged=False,
    )
    payment_candidate = RequirementNode(
        requirement_id="REQ-91",
        title="Online Payment Service Integration",
        description=PAYMENT_QUOTE,
        category="functional",
        source_quote=PAYMENT_QUOTE,
        source_input_id="IN-02",
        state="Unclear",
        approval_status="Pending",
        quote_verified=True,
        review_flagged=False,
    )

    assert compare_requirements(account_candidate, payment_req) is None
    assert compare_requirements(payment_candidate, account_req) is None
    best_account = find_suppressing_overlap(
        account_candidate, [payment_req, account_req]
    )
    assert best_account is not None
    assert best_account.duplicate_of == "REQ-08"
    best_payment = find_suppressing_overlap(payment_candidate, [account_req, payment_req])
    assert best_payment is not None
    assert best_payment.duplicate_of == "REQ-05"
