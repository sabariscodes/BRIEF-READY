from __future__ import annotations

from typing import Any
import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.v1.routes import get_llm_client
from app.core.config import Settings
from app.core.exceptions import GeminiNotConfiguredError, GeminiUpstreamError
from app.llm.gemini_client import GeminiClient
from app.main import create_app
from app.models.schemas import (
    ConflictResolutionInput,
    DecisionWeights,
    DiffRequest,
    GateDecisionInput,
    RawClientInput,
    ReadingOption,
    RequirementNode,
    SharedProjectContext,
)
from app.services.evidence import verify_quote_against_text
from app.services.graph_engine import (
    compute_priority_metrics,
    get_downstream_dependents,
    validate_dependency_graph,
)
from app.services.m5_diff_gate import run_m5_diff_gate
from app.services.metrics import compute_assumption_meter, compute_bqs


# ---------- Deterministic Unit Tests ----------

def test_quote_verification_normalizes_whitespace_case_and_flags_hallucinations() -> None:
    source = 'Build a   modern  e-commerce website with a "simple checkout" process, secure payments, and fast delivery.'
    ok_exact, note1 = verify_quote_against_text("simple checkout", source)
    assert ok_exact is True
    assert note1 is None

    ok_ws_case, note2 = verify_quote_against_text("MODERN E-COMMERCE   WEBSITE", source)
    assert ok_ws_case is True
    assert note2 is None

    bad, note3 = verify_quote_against_text("blockchain loyalty token integration", source)
    assert bad is False
    assert note3 is not None and "Unsupported AI claim" in note3


def test_dependency_graph_cycles_missing_refs_and_duplicates() -> None:
    reqs = [
        RequirementNode(requirement_id="REQ-01", title="Checkout", description="Checkout", depends_on=["REQ-02"]),
        RequirementNode(requirement_id="REQ-02", title="Cart", description="Cart", depends_on=["REQ-01"]),
        RequirementNode(requirement_id="REQ-03", title="Checkout", description="Duplicate title", depends_on=["REQ-99"]),
    ]
    issues = validate_dependency_graph(reqs)
    codes = {i.code for i in issues}
    assert "CIRCULAR_DEPENDENCY" in codes
    assert "UNKNOWN_DEPENDENCY_REF" in codes
    assert "DUPLICATE_REQUIREMENT_TITLE" in codes


def test_priority_formula_and_graph_scope_strips_are_deterministic() -> None:
    reqs = [
        RequirementNode(requirement_id="REQ-01", title="Catalog", description="Product catalog", state="Confirmed", implied_screens=2, implied_tables=1),
        RequirementNode(requirement_id="REQ-02", title="Simple checkout", description="Checkout flow", state="Unclear", depends_on=["REQ-01"], implied_screens=1),
        RequirementNode(requirement_id="REQ-03", title="Payments", description="Payment gateway", state="Missing", depends_on=["REQ-02"], implied_screens=1, implied_tables=1),
        RequirementNode(requirement_id="REQ-04", title="Orders", description="Order confirmation", state="Unclear", depends_on=["REQ-02"], implied_screens=1, implied_tables=1),
    ]
    downstream = get_downstream_dependents("REQ-02", reqs)
    assert downstream == ["REQ-03", "REQ-04"]

    ra = ReadingOption(
        label="A",
        interpretation_title="Guest Checkout",
        implied_functionality=["Basic shopping cart", "Guest checkout with no login", "One-time confirmation"],
        scope_inclusions=["Guest checkout"],
        dependencies=["REQ-01"],
    )
    rb = ReadingOption(
        label="B",
        interpretation_title="Account-Based Checkout",
        implied_functionality=[
            "Customer registration and login",
            "Saved addresses and profile",
            "Order history and order tracking",
            "Admin refund dashboard",
        ],
        scope_inclusions=["User accounts", "Order history", "Admin dashboard"],
        dependencies=["REQ-01", "REQ-03"],
    )

    upd_a, upd_b, strip = compute_priority_metrics("REQ-02", ra, rb, reqs)
    assert upd_b.added_screens_delta > upd_a.added_screens_delta
    assert upd_b.added_tables_delta > upd_a.added_tables_delta
    # B = 2 downstream / (4 - 1) = 0.6667
    assert strip.blocking_impact_b == pytest.approx(2 / 3, abs=0.001)
    assert 0.0 < strip.scope_divergence_d <= 1.0
    assert strip.priority_score_p == pytest.approx(
        round(0.6 * strip.blocking_impact_b + 0.4 * strip.scope_divergence_d, 4),
        abs=0.0005,
    )


def test_bqs_and_assumption_meter_calculations() -> None:
    ctx = SharedProjectContext(
        project_id="p1",
        name="Test",
        raw_inputs=[RawClientInput(input_id="IN-01", text="Build store with login")],
        requirements=[
            RequirementNode(
                requirement_id="REQ-01",
                title="Storefront",
                description="Build store",
                source_quote="Build store",
                quote_verified=True,
                state="Confirmed",
                approval_status="Approved",
            ),
            RequirementNode(
                requirement_id="REQ-02",
                title="Login",
                description="Login flow",
                source_quote="login",
                quote_verified=True,
                state="Unclear",
                approval_status="Pending",
                depends_on=["REQ-01"],
            ),
        ],
    )
    bqs = compute_bqs(ctx)
    assert 0.0 < bqs.total_score < 100.0
    assert sum(c.weight for c in bqs.components) == pytest.approx(1.0)
    meter = compute_assumption_meter(ctx)
    # REQ-01 (weight 2.0: 1 + 1 downstream REQ-02) is Confirmed+Approved; REQ-02 (weight 1.0) is Unclear+Pending -> 1/3 = 33.3%
    assert meter.unconfirmed_percentage == pytest.approx(33.3)
    assert meter.confirmed_percentage == pytest.approx(66.7)
    assert meter.unresolved_count == 1


# ---------- Gemini Client Resilience & Error Handling Tests ----------

@pytest.mark.asyncio
async def test_gemini_client_missing_key_and_invalid_json() -> None:
    client_no_key = GeminiClient(Settings(gemini_api_key=""))
    with pytest.raises(GeminiNotConfiguredError):
        await client_no_key.extract_requirements("Build an app")

    def bad_json_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": "{not-valid-json"}]}}]},
        )

    client_bad = GeminiClient(
        Settings(gemini_api_key="test-key", gemini_max_retries=0),
        transport=httpx.MockTransport(bad_json_handler),
    )
    with pytest.raises(GeminiUpstreamError) as exc_info:
        await client_bad.extract_requirements("Build an app")
    assert exc_info.value.code == "GEMINI_INVALID_JSON"


# ---------- End-to-End 5-Module API Workflow Test ----------

class ScriptedFakeLLM:
    """Deterministic fake LLM provider simulating Gemini structured JSON output for E2E tests."""

    async def extract_requirements(self, raw_text: str) -> dict[str, Any]:
        return {
            "requirements": [
                {
                    "requirement_id": "REQ-01",
                    "title": "E-commerce website",
                    "description": "Build a modern e-commerce website storefront.",
                    "category": "functional",
                    "source_quote": "modern e-commerce website",
                    "state": "Confirmed",
                    "depends_on": [],
                    "ambiguous_terms": ["modern"],
                },
                {
                    "requirement_id": "REQ-02",
                    "title": "Simple checkout process",
                    "description": "Checkout process described as simple without specifying guest vs account.",
                    "category": "functional",
                    "source_quote": "simple checkout process",
                    "state": "Unclear",
                    "depends_on": ["REQ-01"],
                    "ambiguous_terms": ["simple"],
                },
                {
                    "requirement_id": "REQ-03",
                    "title": "Payment gateway selection",
                    "description": "Payment processor and refund rules are omitted.",
                    "category": "missing" if False else "constraint",
                    "source_quote": "",
                    "state": "Missing",
                    "depends_on": ["REQ-02"],
                    "ambiguous_terms": [],
                },
                {
                    "requirement_id": "REQ-04",
                    "title": "Hallucinated AI claim",
                    "description": "Unsupported quote test",
                    "category": "functional",
                    "source_quote": "crypto wallet integration",
                    "state": "Confirmed",
                    "depends_on": [],
                    "ambiguous_terms": [],
                },
            ]
        }

    async def generate_two_readings(
        self, requirement: RequirementNode, all_requirements: list[RequirementNode]
    ) -> dict[str, Any]:
        return {
            "reading_a": {
                "interpretation_title": "Guest Checkout",
                "summary": "No customer login; one-time shipping and payment.",
                "implied_functionality": ["Guest checkout with no login", "Shopping cart", "Order confirmation"],
                "scope_inclusions": ["Guest checkout", "Basic cart"],
                "scope_exclusions": ["Customer accounts", "Order history"],
                "dependencies": ["REQ-01"],
                "assumptions": ["No saved customer profiles needed"],
                "scores": {"requirement_alignment": 8.0, "technical_feasibility": 9.2, "user_experience": 7.8, "dependency_impact": 8.8, "scalability": 6.5},
                "trade_off_explanation": "Fastest MVP delivery with minimal backend tables.",
                "risks": ["No repeat-customer order lookup"],
                "benefits": ["Fast checkout, zero auth tables"],
            },
            "reading_b": {
                "interpretation_title": "Account-Based Checkout",
                "summary": "Full customer registration, saved addresses, and order tracking.",
                "implied_functionality": ["Customer registration and login", "Saved addresses", "Order history and tracking", "Admin dashboard"],
                "scope_inclusions": ["User accounts", "Order history", "Admin refunds"],
                "scope_exclusions": ["Anonymous checkout"],
                "dependencies": ["REQ-01", "REQ-03"],
                "assumptions": ["Users maintain accounts"],
                "scores": {"requirement_alignment": 7.5, "technical_feasibility": 6.5, "user_experience": 8.5, "dependency_impact": 6.0, "scalability": 9.0},
                "trade_off_explanation": "Supports repeat orders and tracking at higher build cost.",
                "risks": ["Larger auth and database surface"],
                "benefits": ["Full customer retention features"],
            },
            "advisory_recommendation": "Reading A",
            "advisory_rationale": "Guest checkout minimizes initial dependencies.",
        }

    async def reconcile_reply(
        self, reply_text: str, existing_requirements: list[RequirementNode]
    ) -> dict[str, Any]:
        return {
            "changes": [
                {
                    "change_kind": "contradiction",
                    "target_requirement_id": "REQ-02",
                    "title": "Simple checkout process",
                    "proposed_description": "Customers must have accounts to track previous orders.",
                    "category": "functional",
                    "source_quote": "Customers should track their previous orders in their accounts",
                    "depends_on": ["REQ-01"],
                    "conflict_explanation": "Contradicts earlier approved Reading A ('Guest checkout — no login needed').",
                    "proposed_resolution": "Merge into Account-Based Checkout (v2) or clarify if guest lookup link suffices.",
                },
                {
                    "change_kind": "addition",
                    "target_requirement_id": None,
                    "title": "Email order receipts",
                    "proposed_description": "Send email order receipts after purchase.",
                    "category": "functional",
                    "source_quote": "email order receipts",
                    "depends_on": ["REQ-02"],
                    "conflict_explanation": "",
                    "proposed_resolution": "Add email notification requirement.",
                },
            ]
        }


def test_full_end_to_end_decision_loop_via_api() -> None:
    app = create_app()
    app.dependency_overrides[get_llm_client] = lambda: ScriptedFakeLLM()
    client = TestClient(app)

    # Health check
    h = client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    # Edge case: empty input rejected cleanly
    empty_resp = client.post("/api/v1/analyze", json={
        "project_id": "proj-e2e",
        "project_name": "E-Shop",
        "raw_text": "   ",
    })
    assert empty_resp.status_code == 422

    # Step 1: Analyze raw client request (M1)
    raw_text = "Build a modern e-commerce website with a simple checkout process, secure payments, and fast delivery."
    r1 = client.post("/api/v1/analyze", json={
        "project_id": "proj-e2e",
        "project_name": "E-Shop",
        "client_name": "Acme Retail",
        "raw_text": raw_text,
    })
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["extracted_count"] == 4
    assert d1["unverified_quote_count"] == 1  # REQ-04 hallucinated quote flagged
    ctx = d1["project_context"]
    reqs_by_id = {r["requirement_id"]: r for r in ctx["requirements"]}
    assert reqs_by_id["REQ-01"]["quote_verified"] is True
    assert reqs_by_id["REQ-01"]["approval_status"] == "Pending"  # Never auto-approved
    assert reqs_by_id["REQ-04"]["quote_verified"] is False
    assert reqs_by_id["REQ-04"]["review_flagged"] is True

    # Step 2: Validate context (/validate)
    v_resp = client.post("/api/v1/validate", json={"project_context": ctx})
    assert v_resp.status_code == 200
    assert any(i["code"] == "UNVERIFIED_SOURCE_QUOTE" for i in v_resp.json()["issues"])
    ctx = v_resp.json()["project_context"]

    # Step 3: Generate Two Readings & evaluate Priority P = 0.6B + 0.4D (M2 & M3)
    r2 = client.post("/api/v1/readings", json={
        "project_context": ctx,
        "requirement_id": "REQ-02",
        "action": "generate",
        "weights": DecisionWeights().model_dump(),
    })
    assert r2.status_code == 200
    ctx = r2.json()["project_context"]
    strip = r2.json()["interpretation"]["scope_strip"]
    assert strip["reading_b_screens"] > strip["reading_a_screens"]
    assert strip["priority_score_p"] > 0

    # Step 4: Human selects Reading A explicitly
    r3 = client.post("/api/v1/readings", json={
        "project_context": ctx,
        "requirement_id": "REQ-02",
        "action": "decide",
        "human_decision": {
            "selected_option": "SelectedA",
            "rationale": "Start lean with guest checkout for v1.",
            "owner": "Rajeswaran D",
        },
    })
    assert r3.status_code == 200
    ctx = r3.json()["project_context"]
    req02_v2 = next(r for r in ctx["requirements"] if r["requirement_id"] == "REQ-02")
    assert req02_v2["state"] == "Confirmed"
    assert req02_v2["approval_status"] == "Approved"
    assert "Guest Checkout" in req02_v2["description"]
    snapshot_v2_num = ctx["version"]

    # Step 5: Client sends contradicting reply (M4)
    r4 = client.post("/api/v1/reconcile", json={
        "project_context": ctx,
        "reply_text": "Customers should track their previous orders in their accounts and get email order receipts.",
    })
    assert r4.status_code == 200
    d4 = r4.json()
    assert len(d4["conflicts_created"]) == 1
    ctx = d4["project_context"]
    # Approved description MUST remain intact (never silently overwritten!)
    req02_held = next(r for r in ctx["requirements"] if r["requirement_id"] == "REQ-02")
    assert req02_held["state"] == "Conflict"
    assert req02_held["approval_status"] == "Approved"
    assert "Guest Checkout" in req02_held["description"]

    # Step 6: Attempting ApproveMerge without resolving conflict MUST fail with 409
    bad_merge = client.post("/api/v1/diff", json={
        "project_context": ctx,
        "action": "apply_gate",
        "gate_decision": {
            "action": "ApproveMerge",
            "conflict_resolutions": [],
            "approved_req_ids": ["REQ-05"],
            "reviewer": "Rajeswaran D",
        },
    })
    assert bad_merge.status_code == 409

    # Step 7: Resolve conflict explicitly & merge (M5)
    conflict_id = d4["conflicts_created"][0]["conflict_id"]
    good_merge = client.post("/api/v1/diff", json={
        "project_context": ctx,
        "action": "apply_gate",
        "gate_decision": {
            "action": "ApproveMerge",
            "conflict_resolutions": [
                {
                    "conflict_id": conflict_id,
                    "resolution": "AdoptNew",
                    "rationale": "Client confirmed account order tracking is mandatory.",
                    "owner": "Rajeswaran D",
                }
            ],
            "approved_req_ids": ["REQ-01", "REQ-05"],
            "reviewer": "Rajeswaran D",
            "note": "Merged v3 with account tracking and email receipts",
        },
    })
    assert good_merge.status_code == 200
    ctx = good_merge.json()["project_context"]
    assert good_merge.json()["snapshot_created"] is not None
    req02_merged = next(r for r in ctx["requirements"] if r["requirement_id"] == "REQ-02")
    assert req02_merged["state"] == "Confirmed"
    assert req02_merged["approval_status"] == "Approved"
    assert "track previous orders" in req02_merged["description"].lower()

    # Step 8: Generate Approved Brief for current state + Decision Replay for v2
    b_now = client.post("/api/v1/brief", json={"project_context": ctx})
    assert b_now.status_code == 200
    brief_now = b_now.json()["brief"]
    approved_ids = {r["requirement_id"] for r in brief_now["confirmed_requirements"]}
    assert "REQ-01" in approved_ids
    assert "REQ-02" in approved_ids
    assert "REQ-05" in approved_ids
    assert "REQ-03" not in approved_ids  # Missing item never in confirmed scope
    assert "REQ-04" not in approved_ids  # Unverified quote never approved

    b_replay = client.post("/api/v1/brief", json={
        "project_context": ctx,
        "snapshot_version": snapshot_v2_num,
    })
    assert b_replay.status_code == 200
    replay_req02 = next(
        r for r in b_replay.json()["brief"]["confirmed_requirements"] if r["requirement_id"] == "REQ-02"
    )
    assert "Guest Checkout" in replay_req02["description"]
