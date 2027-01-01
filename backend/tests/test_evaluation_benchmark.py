from __future__ import annotations

import json
from pathlib import Path
import pytest

from app.core.exceptions import BriefReadyError
from app.models.schemas import AnalyzeRequest, BriefRequest, ReadingsRequest, RequirementNode
from app.services.brief_generator import generate_approved_brief
from app.services.m1_classification import run_m1_classification
from app.services.m3_decision import run_readings_and_decision

DATASET_PATH = Path(__file__).resolve().parent / "eval_dataset.json"


class _EvalDatasetLLM:
    provider_name = "DeterministicEvalMock"

    async def extract_requirements(self, raw_text: str) -> dict:
        low = raw_text.casefold()
        if "clinic" in low:
            return {
                "requirements": [
                    {"requirement_id": "REQ-01", "title": "Doctor booking", "description": "Patients book doctors online.", "category": "functional", "state": "Confirmed", "source_quote": "patients book doctors online", "depends_on": [], "ambiguous_terms": []},
                    {"requirement_id": "REQ-02", "title": "SMS reminders", "description": "Send SMS reminders.", "category": "functional", "state": "Confirmed", "source_quote": "get SMS reminders", "depends_on": ["REQ-01"], "ambiguous_terms": []},
                    {"requirement_id": "REQ-03", "title": "Fast portal performance", "description": "Fast clinic appointment portal.", "category": "non_functional", "state": "Confirmed", "source_quote": "fast clinic appointment portal", "depends_on": [], "ambiguous_terms": ["fast"]},
                    {"requirement_id": "REQ-04", "title": "HIPAA / data retention policy", "description": "Retention & compliance rules missing.", "category": "constraint", "state": "Missing", "source_quote": "", "depends_on": [], "ambiguous_terms": []},
                ]
            }
        if "expense" in low:
            return {
                "requirements": [
                    {"requirement_id": "REQ-01", "title": "Receipt uploads", "description": "Upload expense receipts.", "category": "functional", "state": "Confirmed", "source_quote": "receipt uploads", "depends_on": [], "ambiguous_terms": []},
                    {"requirement_id": "REQ-02", "title": "Manager approval", "description": "Manager approval workflow.", "category": "functional", "state": "Confirmed", "source_quote": "manager approval", "depends_on": ["REQ-01"], "ambiguous_terms": []},
                    {"requirement_id": "REQ-03", "title": "Simple expense tracker", "description": "Simple team expense tracker.", "category": "functional", "state": "Confirmed", "source_quote": "simple team expense tracker", "depends_on": [], "ambiguous_terms": ["simple"]},
                    {"requirement_id": "REQ-04", "title": "Approval threshold rules", "description": "Exact approval limits missing.", "category": "constraint", "state": "Missing", "source_quote": "", "depends_on": ["REQ-02"], "ambiguous_terms": []},
                ]
            }
        if "learning" in low:
            return {
                "requirements": [
                    {"requirement_id": "REQ-01", "title": "Video courses & quizzes", "description": "Video courses and quizzes.", "category": "functional", "state": "Confirmed", "source_quote": "video courses, quizzes", "depends_on": [], "ambiguous_terms": []},
                    {"requirement_id": "REQ-02", "title": "Progress & certificates", "description": "Student progress tracking and completion certificates.", "category": "functional", "state": "Confirmed", "source_quote": "student progress tracking, and completion certificates", "depends_on": ["REQ-01"], "ambiguous_terms": []},
                    {"requirement_id": "REQ-03", "title": "Intuitive learning UX", "description": "Intuitive online learning platform.", "category": "non_functional", "state": "Confirmed", "source_quote": "intuitive online learning platform", "depends_on": [], "ambiguous_terms": ["intuitive"]},
                    {"requirement_id": "REQ-04", "title": "Quiz grading pass threshold", "description": "Minimum passing score missing.", "category": "constraint", "state": "Missing", "source_quote": "", "depends_on": ["REQ-02"], "ambiguous_terms": []},
                ]
            }
        return {
            "requirements": [
                {"requirement_id": "REQ-01", "title": "Product browsing & orders", "description": "Browse products and place orders.", "category": "functional", "state": "Confirmed", "source_quote": "browse products and place orders", "depends_on": [], "ambiguous_terms": []},
                {"requirement_id": "REQ-02", "title": "Order tracking", "description": "Order tracking support.", "category": "functional", "state": "Confirmed", "source_quote": "order tracking", "depends_on": ["REQ-01"], "ambiguous_terms": []},
                {"requirement_id": "REQ-03", "title": "Modern e-commerce design", "description": "Modern e-commerce website.", "category": "non_functional", "state": "Confirmed", "source_quote": "modern e-commerce website", "depends_on": [], "ambiguous_terms": ["modern"]},
                {"requirement_id": "REQ-04", "title": "Secure checkout", "description": "Secure checkout flow.", "category": "functional", "state": "Confirmed", "source_quote": "secure checkout", "depends_on": ["REQ-01"], "ambiguous_terms": ["secure"]},
            ]
        }

    async def generate_two_readings(self, requirement: RequirementNode, all_requirements: list[RequirementNode]) -> dict:
        return {
            "reading_a": {
                "interpretation_title": "Standard Baseline Flow",
                "summary": "Minimal viable scope without extra roles.",
                "implied_functionality": ["Single-step form", "Email confirmation"],
                "scope_inclusions": ["Core flow"],
                "scope_exclusions": ["Admin analytics", "Role-based portal"],
                "dependencies": [],
                "assumptions": ["Default single role"],
            },
            "reading_b": {
                "interpretation_title": "Full Multi-Role & Account Flow",
                "summary": "Includes login, saved state, and admin dashboard.",
                "implied_functionality": ["User login", "Role permissions", "Admin dashboard", "Audit logs"],
                "scope_inclusions": ["Auth screens", "Admin portal"],
                "scope_exclusions": ["Anonymous mode"],
                "dependencies": [],
                "assumptions": ["RBAC required"],
            },
        }


@pytest.mark.asyncio
async def test_multi_domain_evaluation_dataset_deterministic_rules():
    cases = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    assert len(cases) == 4
    llm = _EvalDatasetLLM()

    for case in cases:
        res = await run_m1_classification(
            AnalyzeRequest(project_id=case["id"], project_name=case["domain"], raw_text=case["raw_text"]),
            llm,
        )
        ctx = res.project_context
        confirmed = [r for r in ctx.requirements if r.state == "Confirmed"]
        unclear = [r for r in ctx.requirements if r.state == "Unclear"]
        assert len(confirmed) >= case["expected_confirmed_min"], case["id"]
        assert len(unclear) >= case["expected_unclear_min"], case["id"]
        assert all(r.quote_verified for r in confirmed), case["id"]
        assert all(r.approval_status == "Pending" for r in ctx.requirements), case["id"]

        all_vague = {t.casefold() for r in unclear for t in r.ambiguous_terms}
        for expected_term in case["expected_vague_terms"]:
            assert expected_term in all_vague, (case["id"], expected_term)

        # Verify Two Readings distinctness & P = 0.6B + 0.4D bounds
        m2_res = await run_readings_and_decision(
            ReadingsRequest(project_context=ctx, requirement_id=unclear[0].requirement_id, action="generate"),
            llm,
        )
        assert m2_res.interpretation.scope_strip.scope_divergence_d > 0.0
        assert 0.0 <= m2_res.interpretation.scope_strip.priority_score_p <= 1.0

        # Verify invalid snapshot_version raises 404 SNAPSHOT_NOT_FOUND instead of falling back to current state
        with pytest.raises(BriefReadyError) as exc_info:
            generate_approved_brief(BriefRequest(project_context=ctx, snapshot_version=999))
        assert exc_info.value.status_code == 404
        assert exc_info.value.code == "SNAPSHOT_NOT_FOUND"
