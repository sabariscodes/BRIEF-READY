from __future__ import annotations

import json
import httpx
import pytest

from app.core.config import Settings
from app.core.exceptions import GroqNotConfiguredError, GroqUpstreamError
from app.llm.groq_client import GroqClient


@pytest.mark.asyncio
async def test_groq_client_missing_key_and_invalid_json() -> None:
    client_no_key = GroqClient(Settings(groq_api_key=""))
    with pytest.raises(GroqNotConfiguredError):
        await client_no_key.extract_requirements("Build an app")

    def bad_json_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "{not-valid-json"}}]},
        )

    client_bad = GroqClient(
        Settings(groq_api_key="gsk_test", groq_max_retries=0),
        transport=httpx.MockTransport(bad_json_handler),
    )
    with pytest.raises(GroqUpstreamError) as exc_info:
        await client_bad.extract_requirements("Build an app")
    assert exc_info.value.code == "GROQ_INVALID_JSON"


@pytest.mark.asyncio
async def test_groq_client_extract_requirements_structured_json() -> None:
    captured: dict[str, object] = {}

    def ok_handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "requirements": [
                                        {
                                            "requirement_id": "REQ-01",
                                            "title": "Todo list",
                                            "description": "Users can create tasks.",
                                            "category": "functional",
                                            "source_quote": "todo app",
                                            "state": "Confirmed",
                                            "depends_on": [],
                                            "ambiguous_terms": [],
                                        }
                                    ]
                                }
                            )
                        }
                    }
                ]
            },
        )

    settings = Settings(groq_api_key="gsk_test", groq_model="openai/gpt-oss-120b", groq_max_retries=0)
    assert settings.active_llm_provider == "groq"
    assert settings.active_llm_configured is True

    client = GroqClient(settings, transport=httpx.MockTransport(ok_handler))
    result = await client.extract_requirements("Build a todo app")
    assert captured["url"] == GroqClient.ENDPOINT_URL
    assert captured["auth"] == "Bearer gsk_test"
    assert result["requirements"][0]["requirement_id"] == "REQ-01"
    assert client.provider_name == "Groq"


def test_m1_deterministic_classification_guardrail() -> None:
    from app.models.schemas import RequirementNode
    from app.services.m1_classification import _enforce_classification_rules

    vague = RequirementNode(
        requirement_id="REQ-01",
        title="Checkout process",
        description="Implement a simple checkout process using Stripe.",
        category="functional",
        source_quote="simple checkout process",
        state="Confirmed",
        quote_verified=True,
        ambiguous_terms=[],
    )
    checked_vague, _ = _enforce_classification_rules(vague)
    assert checked_vague.state == "Unclear"
    assert "simple" in [t.casefold() for t in checked_vague.ambiguous_terms]

    clear = RequirementNode(
        requirement_id="REQ-02",
        title="Product cart",
        description="Add items to a shopping cart.",
        category="functional",
        source_quote="add items to a cart",
        state="Confirmed",
        quote_verified=True,
        ambiguous_terms=[],
    )
    checked_clear, _ = _enforce_classification_rules(clear)
    assert checked_clear.state == "Confirmed"

    quantified = RequirementNode(
        requirement_id="REQ-03",
        title="Fast page loads",
        description="Pages load within 200 ms.",
        category="non_functional",
        source_quote="fast page loads under 200 ms",
        state="Confirmed",
        quote_verified=True,
        ambiguous_terms=["fast"],
    )
    checked_quant, _ = _enforce_classification_rules(quantified)
    assert checked_quant.state == "Confirmed"

    unverified = RequirementNode(
        requirement_id="REQ-04",
        title="Crypto checkout",
        description="Pay with crypto.",
        category="functional",
        source_quote="crypto wallet",
        state="Confirmed",
        quote_verified=False,
        ambiguous_terms=[],
    )
    checked_unv, _ = _enforce_classification_rules(unverified)
    assert checked_unv.state == "Unclear"

    missing = RequirementNode(
        requirement_id="REQ-05",
        title="Payment gateway",
        description="Gateway omitted.",
        category="constraint",
        source_quote="",
        state="Missing",
        quote_verified=False,
    )
    checked_missing, _ = _enforce_classification_rules(missing)
    assert checked_missing.state == "Missing"


def test_graph_engine_excludes_negated_capabilities() -> None:
    from app.models.schemas import ReadingOption, RequirementNode
    from app.services.graph_engine import compute_priority_metrics

    reqs = [
        RequirementNode(
            requirement_id="REQ-01",
            title="Storefront",
            description="E-commerce storefront.",
            category="functional",
            state="Confirmed",
            implied_screens=1,
            implied_tables=0,
        ),
        RequirementNode(
            requirement_id="REQ-02",
            title="Simple checkout",
            description="Checkout flow.",
            category="functional",
            state="Unclear",
            depends_on=["REQ-01"],
            implied_screens=1,
            implied_tables=0,
        ),
    ]
    lean = ReadingOption(
        label="A",
        interpretation_title="Guest Checkout",
        summary="Single-page checkout without customer accounts, login, or order history.",
        implied_functionality=["Basic shopping cart", "Guest checkout with no login", "One-time confirmation"],
        scope_inclusions=["Guest checkout"],
        scope_exclusions=["Customer accounts", "Order history"],
        dependencies=["REQ-01"],
    )
    full = ReadingOption(
        label="B",
        interpretation_title="Account Checkout",
        summary="Registration, login, saved addresses, order tracking, and admin refund dashboard.",
        implied_functionality=["Customer login", "Saved addresses", "Order tracking", "Admin dashboard"],
        scope_inclusions=["User accounts", "Order history", "Admin dashboard"],
        dependencies=["REQ-01"],
    )
    ua, ub, strip = compute_priority_metrics("REQ-02", lean, full, reqs)
    assert ua.added_screens_delta <= 3
    assert ua.added_tables_delta == 0
    assert ub.added_screens_delta >= 8
    assert ub.added_tables_delta >= 5
    assert strip.priority_score_p == pytest.approx(
        round(0.6 * strip.blocking_impact_b + 0.4 * strip.scope_divergence_d, 4),
        abs=0.0005,
    )


@pytest.mark.asyncio
async def test_m4_deterministic_exclusion_conflict_and_distinct_missing_preserved() -> None:
    from app.models.schemas import (
        AnalyzeRequest,
        InterpretationRecord,
        ReadingOption,
        ReconcileRequest,
        RequirementNode,
        ScopeStrip,
        SharedProjectContext,
    )
    from app.services.m1_classification import run_m1_classification
    from app.services.m4_reconcile import run_m4_reconcile

    class _FakeLLM:
        provider_name = "Groq"

        async def extract_requirements(self, _raw_text: str):
            return {
                "requirements": [
                    {
                        "requirement_id": "REQ-01",
                        "title": "Secure payments",
                        "description": "Payments must be secure.",
                        "category": "non_functional",
                        "source_quote": "secure payments",
                        "state": "Unclear",
                        "depends_on": [],
                        "ambiguous_terms": ["secure"],
                    },
                    {
                        "requirement_id": "REQ-02",
                        "title": "Payment gateway provider",
                        "description": "Gateway provider omitted.",
                        "category": "constraint",
                        "source_quote": "",
                        "state": "Missing",
                        "depends_on": ["REQ-01"],
                        "ambiguous_terms": [],
                    },
                ]
            }

        async def generate_two_readings(self, _req, _all):
            return {}

        async def reconcile_reply(self, _reply, _reqs, **_kwargs):
            # Simulate LLM routing the contradiction to an unapproved Missing item
            return {
                "changes": [
                    {
                        "change_kind": "modification",
                        "target_requirement_id": "REQ-06",
                        "title": "User accounts vs guest checkout",
                        "proposed_description": "Add customer accounts for order tracking.",
                        "category": "role",
                        "source_quote": "customers should track their previous orders in their accounts",
                        "depends_on": [],
                    }
                ]
            }

    llm = _FakeLLM()
    m1 = await run_m1_classification(
        AnalyzeRequest(project_id="p1", project_name="Shop", raw_text="secure payments"),
        llm,
    )
    assert len(m1.project_context.requirements) == 2
    assert {r.title for r in m1.project_context.requirements} == {
        "Secure payments",
        "Payment gateway provider",
    }

    ctx = SharedProjectContext(
        project_id="p2",
        name="Shop",
        version=2,
        requirements=[
            RequirementNode(
                requirement_id="REQ-02",
                title="Simple checkout process",
                description="Guest checkout only.",
                category="functional",
                source_quote="simple checkout process",
                state="Confirmed",
                approval_status="Approved",
                quote_verified=True,
                version=2,
            ),
            RequirementNode(
                requirement_id="REQ-06",
                title="User accounts vs guest checkout",
                description="Omitted.",
                category="role",
                source_quote="",
                state="Missing",
                approval_status="Pending",
            ),
        ],
        interpretations=[
            InterpretationRecord(
                interpretation_id="INT-01",
                requirement_id="REQ-02",
                source_statement="simple checkout process",
                reading_a=ReadingOption(
                    label="A",
                    interpretation_title="Guest Checkout",
                    summary="No accounts needed.",
                    scope_exclusions=["Customer accounts", "Order history portal"],
                ),
                reading_b=ReadingOption(label="B", interpretation_title="Account Checkout"),
                scope_strip=ScopeStrip(
                    reading_a_screens=2,
                    reading_a_tables=0,
                    reading_a_dependencies=1,
                    reading_b_screens=8,
                    reading_b_tables=5,
                    reading_b_dependencies=3,
                    blocking_impact_b=0.5,
                    scope_divergence_d=0.8,
                    priority_score_p=0.62,
                ),
                review_status="SelectedA",
            )
        ],
    )
    m4 = await run_m4_reconcile(
        ReconcileRequest(
            project_context=ctx,
            reply_text="Actually, customers should track their previous orders in their accounts.",
        ),
        llm,
    )
    assert len(m4.conflicts_created) == 1
    assert m4.conflicts_created[0].affected_requirement_ids[0] == "REQ-02"
    req02 = next(r for r in m4.project_context.requirements if r.requirement_id == "REQ-02")
    assert req02.state == "Conflict"
    assert req02.approval_status == "Approved"
    assert "Guest checkout only." in req02.description


def test_brief_markdown_includes_categories_dependencies_and_checklist() -> None:
    from app.models.schemas import BriefRequest, RequirementNode, SharedProjectContext
    from app.services.brief_generator import generate_approved_brief

    ctx = SharedProjectContext(
        project_id="p3",
        name="Shop",
        version=2,
        requirements=[
            RequirementNode(
                requirement_id="REQ-01",
                title="Catalog",
                description="Product catalog.",
                category="functional",
                state="Confirmed",
                approval_status="Approved",
                quote_verified=True,
                source_quote="catalog",
            ),
            RequirementNode(
                requirement_id="REQ-02",
                title="Checkout SLA",
                description="Under 200ms.",
                category="non_functional",
                state="Confirmed",
                approval_status="Approved",
                quote_verified=True,
                source_quote="under 200ms",
                depends_on=["REQ-01"],
            ),
        ],
    )
    res = generate_approved_brief(BriefRequest(project_context=ctx))
    md = res.brief.markdown_document
    assert "### Functional Requirements" in md
    assert "### Non-Functional Requirements" in md
    assert "## Dependencies" in md
    assert "## Deliverables Checklist" in md


def test_m4_reply_exclusion_matcher_edge_cases() -> None:
    from app.services.m4_reconcile import _reply_hits_exclusion

    excl = ["Customer accounts", "Saved addresses", "Order history portal", "Admin dashboard"]
    # Non-contradicting / negated replies must NOT trigger false positives
    assert _reply_hits_exclusion("We also want email order receipts after checkout.", excl) is None
    assert _reply_hits_exclusion("No customer accounts needed, just send email receipts.", excl) is None
    assert _reply_hits_exclusion("No accounts, saved addresses, or order tracking please.", excl) is None
    assert _reply_hits_exclusion("We do not want login or customer accounts.", excl) is None
    assert _reply_hits_exclusion("Keep guest flow without customer accounts or order history.", excl) is None
    assert _reply_hits_exclusion("Send an admin email notification when a new order arrives.", excl) is None
    # True contradictions MUST be caught (including inflections like save/saved)
    assert _reply_hits_exclusion("Actually, customers should track their previous orders in their accounts.", excl) == "Customer accounts"
    assert _reply_hits_exclusion("Let users save their shipping address for next time.", excl) == "Saved addresses"
    assert _reply_hits_exclusion("Add login so buyers can check order history.", excl) == "Order history portal"
    assert _reply_hits_exclusion("We need an admin dashboard for inventory updates.", excl) == "Admin dashboard"


def test_m4_sla_deadline_conflict_guard() -> None:
    from app.models.schemas import RequirementNode
    from app.services.m4_reconcile import _detect_sla_conflict

    req = RequirementNode(
        requirement_id="REQ-03",
        title="Fast delivery target",
        description="Standard delivery SLA within 5 business days.",
        category="non_functional",
        source_quote="5 business days",
        state="Confirmed",
        approval_status="Approved",
        quote_verified=True,
    )
    hit = _detect_sla_conflict("Actually, delivery must be same-day instead of 5 business days.", req)
    assert hit == ("5 day", "same day")
    assert _detect_sla_conflict("Yes, keep delivery within 5 business days.", req) is None
    assert _detect_sla_conflict("Also send an automated email order receipt after checkout.", req) is None


def test_m1_quantified_business_days_stays_confirmed() -> None:
    from app.models.schemas import RequirementNode
    from app.services.m1_classification import _enforce_classification_rules

    node = RequirementNode(
        requirement_id="REQ-04",
        title="Fast delivery SLA",
        description="Deliver orders within 5 business days.",
        category="non_functional",
        source_quote="fast delivery within 5 business days",
        state="Confirmed",
        approval_status="Pending",
        quote_verified=True,
        ambiguous_terms=["fast"],
    )
    out, _ = _enforce_classification_rules(node)
    assert out.state == "Confirmed"


def test_graph_engine_multi_domain_and_seed_demo_parity() -> None:
    from app.models.schemas import ReadingOption, RequirementNode
    from app.services.graph_engine import compute_priority_metrics

    # Seed Demo parity check (must stay 3/0 vs 10/6, B=0.5, D=0.7975, P=0.619)
    seed_reqs = [
        RequirementNode(requirement_id="REQ-01", title="Storefront", description="Catalog", category="functional", source_quote="x", state="Confirmed", implied_screens=2, implied_tables=1),
        RequirementNode(requirement_id="REQ-02", title="Simple checkout", description="Checkout", category="functional", source_quote="x", state="Unclear", depends_on=["REQ-01"], implied_screens=1, implied_tables=0),
        RequirementNode(requirement_id="REQ-03", title="Secure payments", description="Pay", category="non_functional", source_quote="x", state="Unclear", depends_on=["REQ-02"], implied_screens=1, implied_tables=1),
        RequirementNode(requirement_id="REQ-04", title="Gateway", description="Refunds", category="constraint", source_quote="", state="Missing", depends_on=["REQ-02", "REQ-03"], implied_screens=2, implied_tables=1),
        RequirementNode(requirement_id="REQ-05", title="Fast delivery", description="Load", category="non_functional", source_quote="x", state="Confirmed", depends_on=["REQ-01"], implied_screens=0, implied_tables=0),
    ]
    ra_seed = ReadingOption(
        label="A",
        interpretation_title="Guest Checkout (Lean Storefront)",
        summary="Customers purchase without registering or logging in; basic shipping and payment only.",
        implied_functionality=["Guest checkout with no registration", "Basic shopping cart", "One-time order confirmation email"],
        scope_inclusions=["Guest checkout", "Basic shopping cart", "One-time confirmation"],
        dependencies=["REQ-01"],
    )
    rb_seed = ReadingOption(
        label="B",
        interpretation_title="Account-Based Checkout (Multi-Role Platform)",
        summary="Customer registration/login, saved addresses, order tracking, and admin refund dashboard.",
        implied_functionality=["Customer registration and login", "Saved addresses & payment profiles", "Real-time order tracking & order history", "Admin inventory & refund dashboard"],
        scope_inclusions=["Auth & profiles", "Saved addresses", "Order history", "Admin dashboard"],
        dependencies=["REQ-01", "REQ-03"],
    )
    _, _, s_seed = compute_priority_metrics("REQ-02", ra_seed, rb_seed, seed_reqs)
    assert (s_seed.reading_a_screens, s_seed.reading_a_tables, s_seed.reading_a_dependencies) == (3, 0, 3)
    assert (s_seed.reading_b_screens, s_seed.reading_b_tables, s_seed.reading_b_dependencies) == (10, 6, 4)
    assert s_seed.blocking_impact_b == 0.5
    assert s_seed.scope_divergence_d == 0.7975
    assert s_seed.priority_score_p == 0.619

    # Healthcare Performance non-functional: Reading B (CDN/load balancing/caching) MUST outsize lean A
    h_reqs = [RequirementNode(requirement_id="REQ-02", title="Fast performance", description="Fast portal", category="non_functional", source_quote="fast", state="Unclear", implied_screens=0, implied_tables=0)]
    ha = ReadingOption(
        label="A",
        interpretation_title="Baseline Fast Performance",
        summary="Single-server portal; does not include caching or load balancing.",
        implied_functionality=["Basic page rendering", "Database indexing"],
        scope_inclusions=["Single-server deployment"],
    )
    hb = ReadingOption(
        label="B",
        interpretation_title="Comprehensive Performance Engineering",
        summary="CDN, load balancing, Redis caching, auto-scaling, and monitoring with audit log.",
        implied_functionality=["CDN static delivery", "Load balancing cluster", "Redis caching layer", "Observability monitoring", "Audit log telemetry"],
        scope_inclusions=["Auto-scaling infrastructure", "Caching", "CDN"],
    )
    _, _, s_health = compute_priority_metrics("REQ-02", ha, hb, h_reqs)
    assert s_health.reading_b_screens > s_health.reading_a_screens
    assert s_health.reading_b_tables > s_health.reading_a_tables

