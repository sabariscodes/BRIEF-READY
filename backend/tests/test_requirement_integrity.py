from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.api.v1.routes import get_llm_client
from app.main import create_app
from app.models.schemas import (
    AnalyzeRequest,
    BriefRequest,
    DiffRequest,
    GateDecisionInput,
    HumanReadingDecision,
    RawClientInput,
    ReadingsRequest,
    ReconcileRequest,
    RequirementNode,
    RequirementRevision,
    SharedProjectContext,
    VersionSnapshot,
)
from app.services.brief_generator import generate_approved_brief
from app.services.graph_engine import (
    get_downstream_dependents,
    validate_dependency_graph,
)
from app.services.m1_classification import run_m1_classification
from app.services.m3_decision import run_readings_and_decision
from app.services.m4_reconcile import run_m4_reconcile
from app.services.m5_diff_gate import run_m5_diff_gate
from app.services.requirement_integrity import (
    compare_requirements,
    dependency_rejection_reason,
    find_requirement_overlaps,
    sanitize_new_requirement_dependencies,
)


def _req(
    requirement_id: str,
    title: str,
    description: str,
    source_quote: str = "",
    *,
    state: str = "Unclear",
    approval_status: str = "Pending",
    depends_on: list[str] | None = None,
    quote_verified: bool = True,
) -> RequirementNode:
    return RequirementNode(
        requirement_id=requirement_id,
        title=title,
        description=description,
        category="functional",
        source_quote=source_quote,
        source_input_id="IN-01",
        state=state,  # type: ignore[arg-type]
        approval_status=approval_status,  # type: ignore[arg-type]
        depends_on=depends_on or [],
        quote_verified=quote_verified,
        review_flagged=not quote_verified,
    )


class StubLLM:
    provider_name = "Gemini"

    def __init__(
        self,
        *,
        requirements: list[dict[str, Any]] | None = None,
        changes: list[dict[str, Any]] | None = None,
        readings: dict[str, Any] | None = None,
    ) -> None:
        self.requirements = requirements or []
        self.changes = changes or []
        self.readings = readings or {}

    async def extract_requirements(self, raw_text: str) -> dict[str, Any]:
        return {"requirements": self.requirements}

    async def reconcile_reply(
        self, reply_text: str, existing_requirements: list[RequirementNode]
    ) -> dict[str, Any]:
        return {"changes": self.changes}

    async def generate_two_readings(
        self, requirement: RequirementNode, all_requirements: list[RequirementNode]
    ) -> dict[str, Any]:
        return self.readings


READINGS_PAYLOAD = {
    "reading_a": {
        "interpretation_title": "Direct Buy Now (No Cart)",
        "summary": "Complete purchase directly from product page without cart state.",
        "implied_functionality": ["Buy Now button", "Product page checkout"],
        "scope_inclusions": ["Buy Now", "Direct purchase"],
        "scope_exclusions": ["Cart"],
        "dependencies": ["REQ-01"],
        "assumptions": ["Cart is not required for direct purchase"],
        "scores": {
            "requirement_alignment": 8.5,
            "technical_feasibility": 9.0,
            "user_experience": 8.0,
            "dependency_impact": 8.5,
            "scalability": 7.0,
        },
        "trade_off_explanation": "Smallest direct purchase scope.",
        "risks": ["Separate path from cart checkout"],
        "benefits": ["Fewest dependencies"],
    },
    "reading_b": {
        "interpretation_title": "Buy Now with Account Checkout",
        "summary": "Direct purchase flow that also creates an account order record.",
        "implied_functionality": ["Buy Now button", "Customer account", "Order tracking"],
        "scope_inclusions": ["Buy Now", "Account order"],
        "scope_exclusions": ["Guest-only"],
        "dependencies": ["REQ-01"],
        "assumptions": ["Customer account exists"],
        "scores": {
            "requirement_alignment": 7.5,
            "technical_feasibility": 6.5,
            "user_experience": 8.0,
            "dependency_impact": 6.0,
            "scalability": 8.5,
        },
        "trade_off_explanation": "Adds account order surface.",
        "risks": ["More auth surface"],
        "benefits": ["Order history"],
    },
    "advisory_recommendation": "Reading A",
    "advisory_rationale": "Direct purchase does not require cart capability.",
}


# ---------- Issue 1: dependency modeling ----------

def test_buy_now_dependency_policy_prunes_cart_but_preserves_genuine_dependencies() -> None:
    catalog = _req(
        "REQ-01",
        "Product catalog and storefront",
        "Browse product pages and product details.",
        "product catalog",
    )
    cart = _req(
        "REQ-03",
        "Cart Management",
        "Add and manage products in a shopping cart.",
        "shopping cart",
    )
    buy_now = _req(
        "REQ-18",
        "Direct Purchase via Buy Now Option",
        "Purchase directly from the product page using a Buy Now option.",
        "buy now",
        depends_on=["REQ-03", "REQ-01"],
    )
    checkout = _req(
        "REQ-05",
        "Checkout workflow",
        "Complete checkout using items already in the cart.",
        "checkout",
        depends_on=["REQ-03"],
    )
    payments = _req(
        "REQ-06",
        "Payment processing",
        "Charge payment methods during checkout.",
        "payments",
        depends_on=["REQ-05"],
    )

    assert dependency_rejection_reason(buy_now, cart) is not None
    assert dependency_rejection_reason(buy_now, catalog) is None
    assert dependency_rejection_reason(checkout, cart) is None
    assert dependency_rejection_reason(payments, checkout) is None

    cleaned, warnings = sanitize_new_requirement_dependencies(
        [buy_now, checkout, payments], [catalog, cart]
    )
    by_id = {r.requirement_id: r for r in cleaned}
    assert by_id["REQ-18"].depends_on == ["REQ-01"]
    assert by_id["REQ-05"].depends_on == ["REQ-03"]
    assert by_id["REQ-06"].depends_on == ["REQ-05"]
    assert len(warnings) == 1
    assert "[UNJUSTIFIED_DEPENDENCY_PRUNED]" in warnings[0]
    assert "REQ-18" in warnings[0] and "REQ-03" in warnings[0]

    issues = validate_dependency_graph([catalog, cart, buy_now])
    unjustified = [i for i in issues if i.code == "UNJUSTIFIED_DEPENDENCY"]
    assert len(unjustified) == 1
    assert unjustified[0].requirement_id == "REQ-18"
    assert "does not require cart" in unjustified[0].message
    assert buy_now.depends_on == ["REQ-03", "REQ-01"]


async def test_m1_extraction_prunes_buy_now_cart_dependency_and_traces_warning() -> None:
    raw_text = (
        "Build an e-commerce storefront with product catalog, shopping cart, "
        "Buy Now option to purchase directly from the product page, and disable the shopping cart option."
    )
    llm = StubLLM(
        requirements=[
            {
                "requirement_id": "REQ-01",
                "title": "Product catalog and storefront",
                "description": "Build a product catalog storefront.",
                "category": "functional",
                "source_quote": "product catalog",
                "state": "Confirmed",
                "depends_on": [],
                "ambiguous_terms": [],
            },
            {
                "requirement_id": "REQ-03",
                "title": "Cart Management",
                "description": "Add and manage products in a shopping cart.",
                "category": "functional",
                "source_quote": "shopping cart",
                "state": "Confirmed",
                "depends_on": ["REQ-01"],
                "ambiguous_terms": [],
            },
            {
                "requirement_id": "REQ-13",
                "title": "Disable Shopping Cart",
                "description": "Disable shopping cart functionality.",
                "category": "functional",
                "source_quote": "disable the shopping cart option",
                "state": "Confirmed",
                "depends_on": [],
                "ambiguous_terms": [],
            },
            {
                "requirement_id": "REQ-14",
                "title": "Direct Purchase via Buy Now",
                "description": "Purchase directly from the product page using a Buy Now option.",
                "category": "functional",
                "source_quote": "Buy Now option to purchase directly from the product page",
                "state": "Confirmed",
                "depends_on": ["REQ-03", "REQ-01"],
                "ambiguous_terms": [],
            },
            {
                "requirement_id": "REQ-15",
                "title": "Direct Purchase via Buy Now Option",
                "description": "Allow direct purchase via a Buy Now option on the product page.",
                "category": "functional",
                "source_quote": "Buy Now option to purchase directly from the product page",
                "state": "Confirmed",
                "depends_on": [],
                "ambiguous_terms": [],
            },
            {
                "requirement_id": "REQ-77",
                "title": "Loyalty token checkout",
                "description": "Pay with blockchain loyalty tokens.",
                "category": "functional",
                "source_quote": "blockchain loyalty tokens",
                "state": "Confirmed",
                "depends_on": [],
                "ambiguous_terms": [],
            },
        ]
    )

    resp = await run_m1_classification(
        AnalyzeRequest(
            project_id="p-buy-now",
            project_name="E-Commerce Storefront MVP",
            client_name="Acme",
            raw_text=raw_text,
        ),
        llm,  # type: ignore[arg-type]
    )

    reqs = {r.requirement_id: r for r in resp.project_context.requirements}
    assert set(reqs) == {"REQ-01", "REQ-03", "REQ-13", "REQ-14", "REQ-77"}
    assert resp.extracted_count == 5
    assert reqs["REQ-14"].depends_on == ["REQ-01"]
    assert reqs["REQ-01"].source_quote == "product catalog"
    assert reqs["REQ-14"].source_quote == "Buy Now option to purchase directly from the product page"
    assert reqs["REQ-14"].quote_verified is True
    assert reqs["REQ-13"].title == "Disable Shopping Cart"
    assert reqs["REQ-77"].quote_verified is False
    assert reqs["REQ-77"].state == "Unclear"
    assert reqs["REQ-77"].source_quote == "blockchain loyalty tokens"
    assert any("[UNJUSTIFIED_DEPENDENCY_PRUNED]" in w for w in resp.warnings)
    assert any("[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w for w in resp.warnings)
    assert any("REQ-15" in w and "REQ-14" in w for w in resp.warnings)
    assert "Suppressed 1 duplicate candidate(s)" in resp.project_context.activity_log[-1].summary


# ---------- Issue 2: duplicate and overlap detection ----------

def test_exact_duplicate_requirement_detection() -> None:
    first = _req(
        "REQ-14",
        "Direct Purchase via Buy Now",
        "Purchase directly from the product page using a Buy Now option.",
        "buy now",
    )
    duplicate = _req(
        "REQ-18",
        "Direct Purchase via Buy Now",
        "Purchase directly from the product page using a Buy Now option.",
        "buy now",
    )
    finding = compare_requirements(duplicate, first)
    assert finding is not None
    assert finding.kind == "exact"
    assert finding.duplicate_of == "REQ-14"
    assert finding.similarity == 1.0
    assert finding.same_source_quote is True

    findings = find_requirement_overlaps([first, duplicate])
    assert len(findings) == 1
    assert findings[0].requirement_id == "REQ-18"
    codes = {i.code for i in validate_dependency_graph([first, duplicate])}
    assert "DUPLICATE_REQUIREMENT" in codes
    assert "DUPLICATE_REQUIREMENT_TITLE" in codes


def test_semantic_overlap_detection_for_near_duplicate_buy_now() -> None:
    req14 = _req(
        "REQ-14",
        "Direct Purchase via Buy Now",
        "Purchase directly from the product page using a Buy Now option.",
        "Buy Now option",
    )
    req18 = _req(
        "REQ-18",
        "Direct Purchase via Buy Now Option",
        "Allow direct purchase via a Buy Now option on the product page.",
        "Buy Now option",
    )
    finding = compare_requirements(req18, req14)
    assert finding is not None
    assert finding.kind == "overlap"
    assert finding.duplicate_of == "REQ-14"
    assert finding.similarity >= 0.95
    assert finding.same_source_quote is True

    findings = find_requirement_overlaps([req14, req18])
    assert len(findings) == 1
    issues = validate_dependency_graph([req14, req18])
    overlap_issues = [i for i in issues if i.code == "OVERLAPPING_REQUIREMENT"]
    assert len(overlap_issues) == 1
    assert "human consolidation" in overlap_issues[0].message


def test_separate_related_requirements_remain_separate() -> None:
    disable_cart = _req(
        "REQ-13",
        "Disable Shopping Cart",
        "Disable shopping cart functionality.",
        "disable shopping cart",
    )
    buy_now = _req(
        "REQ-14",
        "Direct Purchase via Buy Now",
        "Purchase directly from the product page using Buy Now.",
        "buy now",
    )
    cart_management = _req(
        "REQ-03",
        "Cart Management",
        "Add and manage products in a shopping cart.",
        "shopping cart",
    )
    pairs = [
        (disable_cart, buy_now),
        (disable_cart, cart_management),
        (buy_now, cart_management),
    ]
    for left, right in pairs:
        assert compare_requirements(left, right) is None
    assert find_requirement_overlaps([disable_cart, buy_now, cart_management]) == []
    codes = {
        i.code
        for i in validate_dependency_graph([disable_cart, buy_now, cart_management])
    }
    assert "DUPLICATE_REQUIREMENT" not in codes
    assert "OVERLAPPING_REQUIREMENT" not in codes


def test_overlap_detected_on_existing_project_without_auto_merge_or_approved_mutation() -> None:
    approved_buy_now = _req(
        "REQ-18",
        "Direct Purchase via Buy Now Option",
        "Purchase directly from the product page using a Buy Now option.",
        "Buy Now option",
        state="Confirmed",
        approval_status="Approved",
    )
    approved_buy_now = approved_buy_now.model_copy(update={"version": 3})
    overlapping = _req(
        "REQ-14",
        "Direct Purchase via Buy Now",
        "Purchasing products directly from product pages with Buy Now.",
        "Buy Now option",
        state="Confirmed",
        approval_status="Approved",
    )
    before = [r.model_dump() for r in [approved_buy_now, overlapping]]
    issues = validate_dependency_graph([approved_buy_now, overlapping])
    assert any(i.code == "OVERLAPPING_REQUIREMENT" for i in issues)
    after = [r.model_dump() for r in [approved_buy_now, overlapping]]
    assert before == after
    assert [r.requirement_id for r in [approved_buy_now, overlapping]] == ["REQ-18", "REQ-14"]
    assert all(r.approval_status == "Approved" for r in [approved_buy_now, overlapping])


async def test_m1_suppresses_duplicate_candidate_without_mutating_existing_approved_requirement() -> None:
    existing = _req(
        "REQ-18",
        "Direct Purchase via Buy Now Option",
        "Purchase directly from the product page using a Buy Now option.",
        "buy now",
        state="Confirmed",
        approval_status="Approved",
        depends_on=["REQ-03"],
    )
    existing = existing.model_copy(
        update={
            "version": 2,
            "history": [
                RequirementRevision(
                    version=1,
                    title=existing.title,
                    description=existing.description,
                    state="Confirmed",
                    approval_status="Approved",
                    source_quote=existing.source_quote,
                    quote_verified=True,
                    change_reason="Approved direct purchase flow",
                )
            ],
        }
    )
    ctx = SharedProjectContext(
        project_id="p-existing-approved",
        name="Existing Project",
        version=2,
        raw_inputs=[RawClientInput(input_id="IN-01", text="buy now")],
        requirements=[
            _req("REQ-03", "Cart Management", "Manage cart items.", "shopping cart"),
            existing,
        ],
    )
    before = existing.model_dump()
    llm = StubLLM(
        requirements=[
            {
                "requirement_id": "REQ-19",
                "title": "Direct Purchase via Buy Now",
                "description": "Purchase directly from the product page using a Buy Now option.",
                "category": "functional",
                "source_quote": "buy now",
                "state": "Confirmed",
                "depends_on": [],
                "ambiguous_terms": [],
            }
        ]
    )
    resp = await run_m1_classification(
        AnalyzeRequest(
            project_id=ctx.project_id,
            project_name=ctx.name,
            client_name="Client",
            raw_text="buy now",
            existing_context=ctx,
        ),
        llm,  # type: ignore[arg-type]
    )
    preserved = next(r for r in resp.project_context.requirements if r.requirement_id == "REQ-18")
    assert preserved.model_dump() == before
    assert preserved.depends_on == ["REQ-03"]
    assert len(resp.project_context.requirements) == 2
    assert resp.extracted_count == 0
    assert any("[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w for w in resp.warnings)
    assert any("[UNJUSTIFIED_DEPENDENCY]" in w for w in resp.warnings)


# ---------- Reconcile, conflict, diff, readings/decisions, replay, API ----------

async def test_m4_suppresses_same_statement_duplicate_and_flags_other_overlap_and_prunes_dep() -> None:
    cart = _req(
        "REQ-03",
        "Cart Management",
        "Add and manage products in a shopping cart.",
        "shopping cart",
        state="Confirmed",
        approval_status="Approved",
    )
    approved_buy_now = _req(
        "REQ-18",
        "Direct Purchase via Buy Now Option",
        "Purchase directly from the product page using a Buy Now option.",
        "Buy Now option",
        state="Confirmed",
        approval_status="Approved",
    )
    ctx = SharedProjectContext(
        project_id="p-reconcile-dup",
        name="Reconcile Duplicates",
        version=2,
        raw_inputs=[RawClientInput(input_id="IN-01", text="shopping cart and Buy Now option")],
        requirements=[cart, approved_buy_now],
    )
    before_existing = [r.model_dump() for r in ctx.requirements]
    reply_text = (
        "Add a Buy Now option for direct purchases. Also add a separate Buy Now option flow "
        "and a Buy Now express checkout."
    )
    llm = StubLLM(
        changes=[
            {
                "change_kind": "addition",
                "target_requirement_id": None,
                "title": "Direct Purchase via Buy Now Option",
                "proposed_description": "Allow direct purchase from product page via Buy Now option.",
                "category": "functional",
                "source_quote": "Buy Now option",
                "depends_on": ["REQ-03"],
                "conflict_explanation": "",
                "proposed_resolution": "",
            },
            {
                "change_kind": "addition",
                "target_requirement_id": None,
                "title": "Direct Purchase via Buy Now Option",
                "proposed_description": "Direct purchase from product page using Buy Now.",
                "category": "functional",
                "source_quote": "Buy Now option for direct purchases",
                "depends_on": [],
                "conflict_explanation": "",
                "proposed_resolution": "",
            },
            {
                "change_kind": "addition",
                "target_requirement_id": None,
                "title": "Buy Now Express Checkout",
                "proposed_description": "Express Buy Now purchase directly from product page with one-click checkout.",
                "category": "functional",
                "source_quote": "Buy Now express checkout",
                "depends_on": ["REQ-03"],
                "conflict_explanation": "",
                "proposed_resolution": "",
            },
        ]
    )
    resp = await run_m4_reconcile(
        ReconcileRequest(project_context=ctx, reply_text=reply_text),
        llm,  # type: ignore[arg-type]
    )
    suppressed = [w for w in resp.reply_quote_warnings if "[DUPLICATE_REQUIREMENT_SUPPRESSED]" in w]
    assert len(suppressed) == 2
    assert any("additional evidence recorded against REQ-18" in w for w in suppressed)
    assert any("[UNJUSTIFIED_DEPENDENCY_PRUNED]" in w for w in resp.reply_quote_warnings)

    pending = resp.project_context.pending_diff
    assert pending is not None
    added = [r for r in pending.proposed_requirements if r.requirement_id not in {"REQ-03", "REQ-18"}]
    assert len(added) == 1
    express = added[0]
    assert express.title == "Buy Now Express Checkout"
    assert express.depends_on == []
    assert express.quote_verified is True
    assert express.approval_status == "Pending"

    reqs_after = {r.requirement_id: r for r in resp.project_context.requirements}
    before_by_id = {entry["requirement_id"]: entry for entry in before_existing}
    assert reqs_after["REQ-03"].model_dump() == before_by_id["REQ-03"]
    req18 = reqs_after["REQ-18"]
    before18 = before_by_id["REQ-18"]
    assert req18.title == before18["title"]
    assert req18.description == before18["description"]
    assert req18.source_quote == before18["source_quote"]
    assert req18.state == before18["state"]
    assert req18.approval_status == before18["approval_status"]
    assert req18.version == before18["version"]
    assert req18.history == approved_buy_now.history
    assert req18.depends_on == before18["depends_on"]
    assert req18.additional_evidence == ["Buy Now option for direct purchases"]


async def test_conflict_detection_and_scope_diff_remain_intact() -> None:
    cart = _req(
        "REQ-03",
        "Cart Management",
        "Add and manage products in a shopping cart.",
        "shopping cart",
        state="Confirmed",
        approval_status="Approved",
    )
    approved_buy_now = _req(
        "REQ-18",
        "Direct Purchase via Buy Now Option",
        "Purchase directly from the product page using a Buy Now option.",
        "Buy Now option",
        state="Confirmed",
        approval_status="Approved",
    )
    ctx = SharedProjectContext(
        project_id="p-conflict-regression",
        name="Conflict Regression",
        version=2,
        raw_inputs=[RawClientInput(input_id="IN-01", text="shopping cart and Buy Now option")],
        requirements=[cart, approved_buy_now],
    )
    reply_text = "Buy Now should add items to the cart before purchase."
    llm = StubLLM(
        changes=[
            {
                "change_kind": "contradiction",
                "target_requirement_id": "REQ-18",
                "title": "Direct Purchase via Buy Now Option",
                "proposed_description": "Buy Now must add items to the cart before purchase.",
                "category": "functional",
                "source_quote": "Buy Now should add items to the cart",
                "depends_on": ["REQ-03"],
                "conflict_explanation": "Contradicts direct purchase without cart.",
                "proposed_resolution": "Keep approved direct Buy Now or adopt cart flow.",
            }
        ]
    )
    reconcile = await run_m4_reconcile(
        ReconcileRequest(project_context=ctx, reply_text=reply_text),
        llm,  # type: ignore[arg-type]
    )
    assert len(reconcile.conflicts_created) == 1
    conflict = reconcile.conflicts_created[0]
    assert "REQ-18" in conflict.affected_requirement_ids
    held = next(
        r for r in reconcile.project_context.requirements if r.requirement_id == "REQ-18"
    )
    assert held.state == "Conflict"
    assert held.approval_status == "Approved"
    assert "Purchase directly from the product page" in held.description
    assert held.depends_on == []
    pending = reconcile.project_context.pending_diff
    assert pending is not None
    assert pending.summary["conflicting"] == 1
    conflicting_line = next(l for l in pending.lines if l.requirement_id == "REQ-18")
    assert conflicting_line.change_type == "conflicting"
    assert conflicting_line.conflict_id == conflict.conflict_id

    compute = run_m5_diff_gate(
        DiffRequest(project_context=reconcile.project_context, action="compute")
    )
    assert compute.scope_diff.summary["conflicting"] == 1
    keep = run_m5_diff_gate(
        DiffRequest(
            project_context=reconcile.project_context,
            action="apply_gate",
            gate_decision=GateDecisionInput(
                action="KeepPrevious",
                reviewer="Reviewer",
                note="Keep approved direct Buy Now scope",
            ),
        )
    )
    restored = next(
        r for r in keep.project_context.requirements if r.requirement_id == "REQ-18"
    )
    assert restored.state == "Confirmed"
    assert restored.approval_status == "Approved"
    assert "Purchase directly from the product page" in restored.description
    assert keep.project_context.conflicts[0].status == "Resolved"
    assert keep.project_context.conflicts[0].resolution_choice == "KeepApproved"


async def test_two_readings_and_decision_preserve_genuine_dependencies_and_avoid_cart_for_buy_now() -> None:
    catalog = _req(
        "REQ-01",
        "Product catalog and storefront",
        "Browse product pages and product details.",
        "product catalog",
        state="Confirmed",
        approval_status="Approved",
    )
    cart = _req(
        "REQ-03",
        "Cart Management",
        "Add and manage products in a shopping cart.",
        "shopping cart",
        depends_on=["REQ-01"],
    )
    checkout = _req(
        "REQ-05",
        "Checkout workflow",
        "Complete checkout using items already in the cart.",
        "checkout",
        depends_on=["REQ-03"],
    )
    buy_now = _req(
        "REQ-18",
        "Direct Purchase via Buy Now Option",
        "Purchase directly from the product page using a Buy Now option.",
        "buy now",
        depends_on=["REQ-01"],
    )
    ctx = SharedProjectContext(
        project_id="p-readings-regression",
        name="Readings Regression",
        raw_inputs=[RawClientInput(input_id="IN-01", text="product catalog shopping cart checkout buy now")],
        requirements=[catalog, cart, checkout, buy_now],
    )
    assert get_downstream_dependents("REQ-03", ctx.requirements) == ["REQ-05"]

    generated = await run_readings_and_decision(
        ReadingsRequest(project_context=ctx, requirement_id="REQ-18", action="generate"),
        StubLLM(readings=READINGS_PAYLOAD),  # type: ignore[arg-type]
    )
    assert generated.interpretation.scope_strip.downstream_affected_ids == []
    assert generated.project_context.requirements[3].depends_on == ["REQ-01"]

    decided = await run_readings_and_decision(
        ReadingsRequest(
            project_context=generated.project_context,
            requirement_id="REQ-18",
            action="decide",
            human_decision=HumanReadingDecision(
                selected_option="SelectedA",
                rationale="Keep direct Buy Now purchase without cart state.",
                owner="Reviewer",
            ),
        ),
        StubLLM(readings=READINGS_PAYLOAD),  # type: ignore[arg-type]
    )
    decided_req = next(
        r for r in decided.project_context.requirements if r.requirement_id == "REQ-18"
    )
    assert decided_req.state == "Confirmed"
    assert decided_req.approval_status == "Approved"
    assert decided_req.depends_on == ["REQ-01"]
    decided_reqs = {r.requirement_id: r for r in decided.project_context.requirements}
    assert decided_reqs["REQ-05"].depends_on == ["REQ-03"]


def test_historical_decision_replay_and_snapshots_remain_unchanged() -> None:
    current_catalog = _req(
        "REQ-01",
        "Product catalog and storefront",
        "Browse product pages.",
        "product catalog",
        state="Confirmed",
        approval_status="Approved",
    )
    current_buy_now = _req(
        "REQ-18",
        "Direct Purchase via Buy Now Option",
        "Purchase directly from the product page using a Buy Now option.",
        "buy now",
        state="Confirmed",
        approval_status="Approved",
        depends_on=["REQ-01"],
    )
    current_cart = _req(
        "REQ-03",
        "Cart Management",
        "Add and manage products in a shopping cart.",
        "shopping cart",
        state="Confirmed",
        approval_status="Approved",
    )
    historical_buy_now = current_buy_now.model_copy(update={"depends_on": ["REQ-03"]})
    snapshot = VersionSnapshot(
        version=1,
        trigger_action="M3_HUMAN_DECISION",
        summary="Historical approval with legacy dependency",
        requirements=[current_catalog, current_cart, historical_buy_now],
        interpretations=[],
        decisions=[],
        conflicts=[],
        bqs_score=70.0,
        assumption_unconfirmed_pct=20.0,
    )
    ctx = SharedProjectContext(
        project_id="p-replay-integrity",
        name="Replay Integrity",
        version=2,
        raw_inputs=[RawClientInput(input_id="IN-01", text="product catalog shopping cart buy now")],
        requirements=[current_catalog, current_cart, current_buy_now],
        snapshots=[snapshot],
    )
    before_snapshot = ctx.snapshots[0].model_dump()
    brief = generate_approved_brief(
        BriefRequest(project_context=ctx, snapshot_version=1)
    )
    replayed_buy_now = next(
        r for r in brief.brief.confirmed_requirements if r.requirement_id == "REQ-18"
    )
    assert brief.replay_version == 1
    assert replayed_buy_now.depends_on == ["REQ-03"]
    assert ctx.snapshots[0].model_dump() == before_snapshot
    current_req = next(r for r in ctx.requirements if r.requirement_id == "REQ-18")
    assert current_req.depends_on == ["REQ-01"]


def test_analyze_and_validate_api_responses_remain_compatible() -> None:
    raw_text = "Build storefront with product catalog and shopping cart and Buy Now option."
    llm = StubLLM(
        requirements=[
            {
                "requirement_id": "REQ-01",
                "title": "Product catalog and storefront",
                "description": "Build product catalog storefront.",
                "category": "functional",
                "source_quote": "product catalog",
                "state": "Confirmed",
                "depends_on": [],
                "ambiguous_terms": [],
            },
            {
                "requirement_id": "REQ-03",
                "title": "Cart Management",
                "description": "Add and manage products in a shopping cart.",
                "category": "functional",
                "source_quote": "shopping cart",
                "state": "Confirmed",
                "depends_on": ["REQ-01"],
                "ambiguous_terms": [],
            },
            {
                "requirement_id": "REQ-18",
                "title": "Direct Purchase via Buy Now Option",
                "description": "Purchase directly from the product page using a Buy Now option.",
                "category": "functional",
                "source_quote": "Buy Now option",
                "state": "Confirmed",
                "depends_on": ["REQ-03", "REQ-01"],
                "ambiguous_terms": [],
            },
        ]
    )
    app = create_app()
    app.dependency_overrides[get_llm_client] = lambda: llm
    client = TestClient(app)

    resp = client.post(
        "/api/v1/analyze",
        json={
            "project_id": "p-api-compat",
            "project_name": "API Compatibility",
            "client_name": "Client",
            "raw_text": raw_text,
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert {
        "project_context",
        "extracted_count",
        "unverified_quote_count",
        "warnings",
        "bqs",
        "assumption_meter",
    }.issubset(payload.keys())
    assert isinstance(payload["warnings"], list)
    assert any("[UNJUSTIFIED_DEPENDENCY_PRUNED]" in w for w in payload["warnings"])
    reqs = {r["requirement_id"]: r for r in payload["project_context"]["requirements"]}
    assert reqs["REQ-18"]["depends_on"] == ["REQ-01"]
    assert reqs["REQ-18"]["approval_status"] == "Pending"
    assert reqs["REQ-18"]["source_quote"] == "Buy Now option"

    validate_resp = client.post(
        "/api/v1/validate",
        json={"project_context": payload["project_context"]},
    )
    assert validate_resp.status_code == 200
    validated = validate_resp.json()
    assert {"valid", "project_context", "issues", "bqs", "assumption_meter"}.issubset(
        validated.keys()
    )
    assert not any(
        i["code"] == "UNJUSTIFIED_DEPENDENCY" for i in validated["issues"]
    )
