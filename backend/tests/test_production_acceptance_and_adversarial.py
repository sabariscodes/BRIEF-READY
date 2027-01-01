from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.v1.routes import FallbackLLMClient
from app.core.config import Settings
from app.core.exceptions import BriefReadyError
from app.main import create_app
from app.models.schemas import (
    AnalyzeRequest,
    BriefRequest,
    DecisionWeights,
    DiffRequest,
    GateDecisionInput,
    HumanReadingDecision,
    ReadingOption,
    ReadingsRequest,
    ReconcileRequest,
    RequirementNode,
    SharedProjectContext,
)
from app.services.brief_generator import generate_approved_brief
from app.services.graph_engine import compute_priority_metrics, validate_dependency_graph
from app.services.m1_classification import run_m1_classification
from app.services.m2_readings import evaluate_alternatives_deterministic
from app.services.m3_decision import run_readings_and_decision
from app.services.m4_reconcile import run_m4_reconcile
from app.services.m5_diff_gate import run_m5_diff_gate


class _ScenarioLLM:
    provider_name = "Groq"

    async def extract_requirements(self, raw_text: str) -> dict:
        return {
            "requirements": [
                {
                    "requirement_id": "REQ-01",
                    "title": "Product browsing",
                    "description": "Customers can browse products.",
                    "category": "functional",
                    "state": "Confirmed",
                    "source_quote": "browse products",
                    "depends_on": [],
                    "ambiguous_terms": [],
                },
                {
                    "requirement_id": "REQ-02",
                    "title": "Shopping cart",
                    "description": "Customers can add items to a cart.",
                    "category": "functional",
                    "state": "Confirmed",
                    "source_quote": "add items to a cart",
                    "depends_on": ["REQ-01"],
                    "ambiguous_terms": [],
                },
                {
                    "requirement_id": "REQ-03",
                    "title": "Purchase & checkout flow",
                    "description": "Customers can purchase items.",
                    "category": "functional",
                    "state": "Unclear",
                    "source_quote": "purchase them",
                    "depends_on": ["REQ-02"],
                    "ambiguous_terms": ["purchase"],
                },
                {
                    "requirement_id": "REQ-04",
                    "title": "Modern mobile support",
                    "description": "Modern e-commerce website supporting mobile users.",
                    "category": "non_functional",
                    "state": "Confirmed",  # LLM claims Confirmed, Python must downgrade due to "modern"
                    "source_quote": "modern e-commerce website",
                    "depends_on": [],
                    "ambiguous_terms": ["modern"],
                },
                {
                    "requirement_id": "REQ-05",
                    "title": "Admin dashboard",
                    "description": "Provide an admin dashboard.",
                    "category": "functional",
                    "state": "Confirmed",
                    "source_quote": "provide an admin dashboard",
                    "depends_on": ["REQ-03"],
                    "ambiguous_terms": [],
                },
                {
                    "requirement_id": "REQ-06",
                    "title": "Payment gateway selection",
                    "description": "Payment gateway provider not specified.",
                    "category": "constraint",
                    "state": "Missing",
                    "source_quote": "",
                    "depends_on": ["REQ-03"],
                    "ambiguous_terms": [],
                },
                {
                    "requirement_id": "REQ-07",
                    "title": "Hallucinated crypto wallet",
                    "description": "Must support Solana wallet login.",
                    "category": "functional",
                    "state": "Confirmed",  # Unsupported quote must be downgraded
                    "source_quote": "Solana wallet login",
                    "depends_on": [],
                    "ambiguous_terms": [],
                },
            ]
        }

    async def generate_two_readings(self, requirement: RequirementNode, all_requirements: list[RequirementNode]) -> dict:
        return {
            "reading_a": {
                "interpretation_title": "Guest Checkout",
                "summary": "Customers purchase without registering.",
                "implied_functionality": ["Guest shipping form", "Order confirmation"],
                "scope_inclusions": ["Guest checkout flow"],
                "scope_exclusions": ["Customer accounts", "Order history"],
                "dependencies": ["REQ-02"],
                "assumptions": ["Email receipt only"],
            },
            "reading_b": {
                "interpretation_title": "Account-Based Checkout",
                "summary": "Customers must register/login with saved addresses and order history.",
                "implied_functionality": ["User login", "Registration", "Saved addresses", "Order history"],
                "scope_inclusions": ["Auth screens", "Order tracking dashboard"],
                "scope_exclusions": ["Anonymous checkout"],
                "dependencies": ["REQ-02"],
                "assumptions": ["Password reset required"],
            },
        }

    async def reconcile_reply(self, reply_text: str, existing_requirements: list[RequirementNode], **kwargs) -> dict:
        return {
            "changes": [
                {
                    "change_type": "add",
                    "target_requirement_id": None,
                    "title": "Promo code discounts",
                    "description": "Support coupon codes during checkout.",
                    "category": "functional",
                    "source_quote": "promo code discounts",
                    "reason": "Client requested promo codes.",
                    "depends_on": ["REQ-03"],
                },
                {
                    "change_type": "add",
                    "target_requirement_id": None,
                    "title": "Wishlist saving",
                    "description": "Allow saving items to a wishlist.",
                    "category": "functional",
                    "source_quote": "save items to a wishlist",
                    "reason": "Client requested wishlist.",
                    "depends_on": ["REQ-01"],
                },
                {
                    "change_type": "add",
                    "target_requirement_id": None,
                    "title": "Dark mode theme",
                    "description": "Optional dark mode UI theme.",
                    "category": "non_functional",
                    "source_quote": "dark mode",
                    "reason": "Client mentioned dark mode.",
                    "depends_on": [],
                },
                {
                    "change_type": "contradiction",
                    "target_requirement_id": "REQ-03",
                    "title": "Purchase & checkout flow",
                    "description": "Customers must log in and view order history.",
                    "category": "functional",
                    "source_quote": "customers must log in to view order history",
                    "reason": "Contradicts approved Guest Checkout decision.",
                    "depends_on": ["REQ-02"],
                },
            ]
        }


@pytest.mark.asyncio
async def test_phase2_m1_downgrades_vague_and_hallucinated_claims():
    req = AnalyzeRequest(
        project_id="p2",
        project_name="E-Commerce",
        raw_text=(
            "Build a modern e-commerce website where customers can browse products, "
            "add items to a cart and purchase them. It should support mobile users "
            "and provide an admin dashboard."
        ),
    )
    res = await run_m1_classification(req, _ScenarioLLM())
    by_id = {r.requirement_id: r for r in res.project_context.requirements}

    # Vague "modern" cannot remain Confirmed
    assert by_id["REQ-04"].state == "Unclear"
    assert by_id["REQ-04"].quote_verified is True

    # Hallucinated quote cannot remain Confirmed
    assert by_id["REQ-07"].state == "Unclear"
    assert by_id["REQ-07"].quote_verified is False
    assert all(r.approval_status == "Pending" for r in res.project_context.requirements)


def test_phase3_and_phase4_graph_cycles_empty_and_superficial_readings():
    # Empty / single-node graph does not divide by zero
    single = [RequirementNode(requirement_id="REQ-01", title="Checkout", description="Checkout", category="functional", source_quote="checkout", quote_verified=True, state="Unclear")]
    ra = ReadingOption(label="A", interpretation_title="Same", summary="Same", implied_functionality=["Cart"])
    rb = ReadingOption(label="B", interpretation_title="Same", summary="Same", implied_functionality=["Cart"])
    _, _, strip = compute_priority_metrics("REQ-01", ra, rb, single)
    assert strip.blocking_impact_b == 0.0
    assert strip.scope_divergence_d == 0.0
    assert strip.priority_score_p == 0.0

    # Circular dependency graph handled safely without infinite recursion
    cyc = [
        RequirementNode(requirement_id="REQ-01", title="A", description="A", category="functional", state="Unclear", depends_on=["REQ-02"]),
        RequirementNode(requirement_id="REQ-02", title="B", description="B", category="functional", state="Confirmed", depends_on=["REQ-01"]),
    ]
    issues = validate_dependency_graph(cyc)
    assert any(i.code == "CIRCULAR_DEPENDENCY" for i in issues)
    _, _, cyc_strip = compute_priority_metrics("REQ-01", ra, rb, cyc)
    assert 0.0 <= cyc_strip.priority_score_p <= 1.0

    # Out-of-range LLM scores are clamped [0, 10] and heuristic disclaimer included
    interp_mock = type("I", (), {
        "requirement_id": "REQ-01",
        "interpretation_id": "INT-01",
        "reading_a": ra,
        "reading_b": rb,
        "scope_strip": strip,
    })()
    comp = evaluate_alternatives_deterministic(
        interp_mock,
        {"scores": {"requirement_alignment": 999, "technical_feasibility": -5}},
        {"scores": {"requirement_alignment": "bad"}},
        DecisionWeights(),
    )
    assert 0.0 <= comp.alternatives[0].scores["requirement_alignment"] <= 10.0
    assert 0.0 <= comp.alternatives[0].scores["technical_feasibility"] <= 10.0
    assert "heuristic" in comp.advisory_rationale.lower()


@pytest.mark.asyncio
async def test_phase8_llm_failover_and_error_handling():
    class _FailingLLM:
        provider_name = "Groq"
        async def extract_requirements(self, raw_text: str) -> dict:
            raise BriefReadyError(code="GROQ_TIMEOUT", message="Timed out", status_code=504)
        async def generate_two_readings(self, *a, **kw) -> dict:
            raise BriefReadyError(code="GROQ_RATE_LIMIT", message="429", status_code=429)
        async def reconcile_reply(self, *a, **kw) -> dict:
            raise BriefReadyError(code="GROQ_UNAVAILABLE", message="503", status_code=503)

    class _WorkingGemini:
        provider_name = "Gemini"
        async def extract_requirements(self, raw_text: str) -> dict:
            return {"requirements": []}
        async def generate_two_readings(self, *a, **kw) -> dict:
            return {"reading_a": {}, "reading_b": {}}
        async def reconcile_reply(self, *a, **kw) -> dict:
            return {"changes": []}

    fb = FallbackLLMClient(_FailingLLM(), _WorkingGemini())
    res = await fb.extract_requirements("Build app")
    assert res == {"requirements": []}
    assert fb.provider_name == "Gemini"

    # 429 rate-limit is not silently swallowed as upstream 502/503/504 unless configured; raises cleanly
    with pytest.raises(BriefReadyError) as exc_info:
        await fb.generate_two_readings(None, [])  # type: ignore[arg-type]
    assert exc_info.value.status_code == 429


@pytest.mark.asyncio
async def test_phase11_full_ecommerce_e2e_acceptance_and_brief_integrity():
    llm = _ScenarioLLM()
    raw_request = (
        "Build a modern e-commerce website where customers can browse products, "
        "add items to a cart and purchase them. It should support mobile users "
        "and provide an admin dashboard."
    )
    # 1-3. Intake & M1 classification
    m1_res = await run_m1_classification(
        AnalyzeRequest(project_id="e2e-shop", project_name="E2E Shop", raw_text=raw_request),
        llm,
    )
    ctx = m1_res.project_context
    assert any(r.requirement_id == "REQ-03" and r.state == "Unclear" for r in ctx.requirements)

    # 4-7. M2 Two Readings + M3 Human Decision (Select Guest Checkout on REQ-03)
    m2_res = await run_readings_and_decision(
        ReadingsRequest(project_context=ctx, requirement_id="REQ-03", action="generate"),
        llm,
    )
    ctx = m2_res.project_context
    assert m2_res.decision_evaluation.priority_score == m2_res.interpretation.scope_strip.priority_score_p

    m3_res = await run_readings_and_decision(
        ReadingsRequest(
            project_context=ctx,
            requirement_id="REQ-03",
            action="decide",
            weights=DecisionWeights(),
            human_decision=HumanReadingDecision(
                selected_option="SelectedA",
                rationale="Launch fast with guest checkout.",
                owner="Lead Dev",
            ),
        ),
        llm,
    )
    ctx = m3_res.project_context
    req03 = next(r for r in ctx.requirements if r.requirement_id == "REQ-03")
    assert req03.approval_status == "Approved"
    assert req03.state == "Confirmed"

    # 8-10. M4 Follow-up with 3 new items + 1 contradiction on approved REQ-03
    m4_res = await run_m4_reconcile(
        ReconcileRequest(
            project_context=ctx,
            reply_text=(
                "Please add promo code discounts, save items to a wishlist, and dark mode. "
                "Also customers must log in to view order history."
            ),
        ),
        llm,
    )
    ctx = m4_res.project_context
    assert len(m4_res.conflicts_created) >= 1
    assert any(c.status == "Open" and "REQ-03" in c.affected_requirement_ids for c in ctx.conflicts)

    # 11-14. M5 Scope Diff: Resolve conflict (KeepApproved), approve promo codes, reject dark mode, leave wishlist pending
    open_conf = next(c for c in ctx.conflicts if c.status == "Open")
    added_lines = [l for l in ctx.pending_diff.lines if l.change_type == "added"]
    promo_id = next(l.requirement_id for l in added_lines if "Promo" in l.title)
    dark_id = next(l.requirement_id for l in added_lines if "Dark" in l.title)
    wish_id = next(l.requirement_id for l in added_lines if "Wishlist" in l.title)

    # Resolve conflict first, then selective merge
    gate1 = run_m5_diff_gate(
        DiffRequest(
            project_context=ctx,
            action="apply_gate",
            gate_decision=GateDecisionInput(
                action="ApproveMerge",
                conflict_resolutions=[
                    {
                        "conflict_id": open_conf.conflict_id,
                        "resolution": "KeepApproved",
                        "rationale": "Keep guest checkout for MVP.",
                    }
                ],
                approved_req_ids=[promo_id],
                rejected_req_ids=[dark_id],
                reviewer="Lead Dev",
            ),
        )
    )
    ctx = gate1.project_context

    # 15. Verify Decision Replay snapshots exist & are ordered
    assert len(ctx.snapshots) >= 3
    assert ctx.snapshots[-1].version == ctx.version

    # 16-17. Final Approved Brief Integrity: promo approved, dark rejected, wishlist still pending -> ONLY approved in confirmed scope
    brief_res = generate_approved_brief(BriefRequest(project_context=ctx))
    confirmed_titles = {r.title for r in brief_res.brief.confirmed_requirements}
    unresolved_titles = {r.get("title") if isinstance(r, dict) else r.title for r in brief_res.brief.unresolved_questions}

    assert "Promo code discounts" in confirmed_titles
    assert "Dark mode theme" not in confirmed_titles
    assert "Wishlist saving" not in confirmed_titles
    assert ctx.pending_diff is not None
    assert any(l.title == "Wishlist saving" for l in ctx.pending_diff.lines)
    assert "Hallucinated crypto wallet" not in confirmed_titles
    assert "Hallucinated crypto wallet" in unresolved_titles
