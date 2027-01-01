from __future__ import annotations

from typing import Any

from app.models.schemas import (
    AnalyzeRequest,
    DiffRequest,
    GateDecisionInput,
    ReconcileRequest,
    SharedProjectContext,
)
from app.services.m1_classification import run_m1_classification
from app.services.m4_reconcile import run_m4_reconcile
from app.services.m5_diff_gate import run_m5_diff_gate
from app.services.metrics import compute_assumption_meter, compute_bqs


INITIAL_TEXT = (
    "Build an online storefront for customers. "
    "Customers must be able to browse products."
)
INITIAL_ITEMS: list[dict[str, Any]] = [
    {
        "requirement_id": "REQ-01",
        "title": "Online storefront",
        "description": "Build an online storefront for customers.",
        "category": "deliverable",
        "source_quote": "online storefront",
        "state": "Confirmed",
        "depends_on": [],
        "ambiguous_terms": [],
    },
    {
        "requirement_id": "REQ-02",
        "title": "Product browsing",
        "description": "Customers must be able to browse products.",
        "category": "functional",
        "source_quote": "browse products",
        "state": "Confirmed",
        "depends_on": [],
        "ambiguous_terms": [],
    },
]


class ExtractionLLM:
    provider_name = "Gemini"

    def __init__(self, requirements: list[dict[str, Any]]) -> None:
        self.requirements = requirements

    async def extract_requirements(self, raw_text: str) -> dict[str, Any]:
        return {"requirements": self.requirements}


class ReconcileLLM:
    provider_name = "Gemini"

    def __init__(self, changes: list[dict[str, Any]]) -> None:
        self.changes = changes

    async def reconcile_reply(
        self, reply_text: str, existing_requirements: list[Any]
    ) -> dict[str, Any]:
        return {"changes": self.changes}


async def _initial_project(
    project_id: str = "p-snapshot-timeline",
    project_name: str = "Snapshot Timeline Test",
    items: list[dict[str, Any]] | None = None,
    raw_text: str = INITIAL_TEXT,
):
    return await run_m1_classification(
        AnalyzeRequest(
            project_id=project_id,
            project_name=project_name,
            client_name="Client",
            raw_text=raw_text,
        ),
        ExtractionLLM(items if items is not None else INITIAL_ITEMS),  # type: ignore[arg-type]
    )


def _addition_change(title: str, description: str, quote: str) -> dict[str, Any]:
    return {
        "change_kind": "addition",
        "target_requirement_id": None,
        "title": title,
        "proposed_description": description,
        "category": "functional",
        "source_quote": quote,
        "depends_on": [],
        "conflict_explanation": "",
        "proposed_resolution": "",
    }


async def test_initial_m1_extraction_creates_exactly_one_valid_initial_snapshot() -> None:
    resp = await _initial_project()
    ctx = resp.project_context

    assert len(ctx.snapshots) == 1
    snapshot = ctx.snapshots[0]
    assert snapshot.version == 1
    assert snapshot.snapshot_id == "SNAP-p-snapshot-timeline-v1"
    assert snapshot.project_id == ctx.project_id
    assert snapshot.trigger_action == "M1_ANALYZE"
    assert snapshot.summary == "Initial M1 extraction (2 items, 0 unverified)."
    assert [r.requirement_id for r in snapshot.requirements] == ["REQ-01", "REQ-02"]
    assert snapshot.bqs_score == compute_bqs(ctx).total_score
    assert (
        snapshot.assumption_unconfirmed_pct
        == compute_assumption_meter(ctx).unconfirmed_percentage
    )


async def test_followup_m1_does_not_append_duplicate_v1_snapshot() -> None:
    initial = await _initial_project()
    ctx = initial.project_context
    old_snapshot_dumps = [snapshot.model_dump() for snapshot in ctx.snapshots]
    followup_text = INITIAL_TEXT + " Customers must be able to filter products."
    followup_items = [
        {
            "requirement_id": "REQ-03",
            "title": "Product filtering",
            "description": "Customers must be able to filter products.",
            "category": "functional",
            "source_quote": "filter products",
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        }
    ]

    followup = await run_m1_classification(
        AnalyzeRequest(
            project_id=ctx.project_id,
            project_name=ctx.name,
            client_name=ctx.client_name,
            raw_text=followup_text,
            existing_context=ctx,
        ),
        ExtractionLLM(followup_items),  # type: ignore[arg-type]
    )

    updated = followup.project_context
    assert updated.version == 1
    assert len(updated.snapshots) == 1
    assert [s.version for s in updated.snapshots] == [1]
    assert [s.model_dump() for s in updated.snapshots] == old_snapshot_dumps
    assert any(r.requirement_id == "REQ-03" for r in updated.requirements)
    assert len({s.snapshot_id for s in updated.snapshots if s.snapshot_id}) == 1


async def test_followup_m1_preserves_legacy_duplicate_snapshots_without_deleting_or_rewriting() -> None:
    initial = await _initial_project()
    ctx = initial.project_context
    first = ctx.snapshots[0]
    legacy_duplicate = first.model_copy(
        deep=True,
        update={
            "snapshot_id": "",
            "summary": "Legacy duplicate v1 snapshot (2 items).",
            "timestamp": "2026-01-02T00:00:00+00:00",
        },
    )
    legacy_ctx = ctx.model_copy(
        update={"snapshots": [first.model_copy(deep=True), legacy_duplicate]}
    )
    before = [s.model_dump() for s in legacy_ctx.snapshots]
    followup_text = INITIAL_TEXT + " Customers must be able to filter products."
    followup_items = [
        {
            "requirement_id": "REQ-03",
            "title": "Product filtering",
            "description": "Customers must be able to filter products.",
            "category": "functional",
            "source_quote": "filter products",
            "state": "Confirmed",
            "depends_on": [],
            "ambiguous_terms": [],
        }
    ]

    followup = await run_m1_classification(
        AnalyzeRequest(
            project_id=legacy_ctx.project_id,
            project_name=legacy_ctx.name,
            client_name=legacy_ctx.client_name,
            raw_text=followup_text,
            existing_context=legacy_ctx,
        ),
        ExtractionLLM(followup_items),  # type: ignore[arg-type]
    )

    assert len(followup.project_context.snapshots) == 2
    assert [s.model_dump() for s in followup.project_context.snapshots] == before
    assert [s.version for s in followup.project_context.snapshots] == [1, 1]


async def test_multiple_approved_versions_receive_unique_ordered_snapshot_labels() -> None:
    initial = await _initial_project()
    ctx = initial.project_context
    v1_dump = ctx.snapshots[0].model_dump()

    first_quote = "Customers must be able to view order history."
    first_m4 = await run_m4_reconcile(
        ReconcileRequest(project_context=ctx, reply_text=first_quote),
        ReconcileLLM(
            [
                _addition_change(
                    "Order history",
                    first_quote,
                    "view order history",
                )
            ]
        ),  # type: ignore[arg-type]
    )
    first_pending = first_m4.project_context.pending_diff
    assert first_pending is not None
    first_added_ids = [
        line.requirement_id
        for line in first_pending.lines
        if line.change_type == "added"
    ]
    assert len(first_added_ids) == 1
    first_merge = run_m5_diff_gate(
        DiffRequest(
            project_context=first_m4.project_context,
            action="apply_gate",
            gate_decision=GateDecisionInput(
                action="ApproveMerge",
                conflict_resolutions=[],
                approved_req_ids=first_added_ids,
                rejected_req_ids=[],
                reviewer="Reviewer",
                note="Approve order history.",
            ),
        )
    )
    ctx_v2 = first_merge.project_context
    assert ctx_v2.version == 2
    assert [s.version for s in ctx_v2.snapshots] == [1, 2]
    v2_dump = ctx_v2.snapshots[-1].model_dump()
    v2_snapshot_dump = ctx_v2.snapshots[-1].model_dump()

    second_quote = "Customers must be able to track shipment status."
    second_m4 = await run_m4_reconcile(
        ReconcileRequest(project_context=ctx_v2, reply_text=second_quote),
        ReconcileLLM(
            [
                _addition_change(
                    "Shipment tracking",
                    second_quote,
                    "track shipment status",
                )
            ]
        ),  # type: ignore[arg-type]
    )
    second_pending = second_m4.project_context.pending_diff
    assert second_pending is not None
    second_added_ids = [
        line.requirement_id
        for line in second_pending.lines
        if line.change_type == "added"
    ]
    assert len(second_added_ids) == 1
    second_merge = run_m5_diff_gate(
        DiffRequest(
            project_context=second_m4.project_context,
            action="apply_gate",
            gate_decision=GateDecisionInput(
                action="ApproveMerge",
                conflict_resolutions=[],
                approved_req_ids=second_added_ids,
                rejected_req_ids=[],
                reviewer="Reviewer",
                note="Approve shipment tracking.",
            ),
        )
    )
    ctx_v3 = second_merge.project_context

    assert ctx_v3.version == 3
    assert [s.version for s in ctx_v3.snapshots] == [1, 2, 3]
    assert [s.snapshot_id for s in ctx_v3.snapshots] == [
        "SNAP-p-snapshot-timeline-v1",
        "SNAP-p-snapshot-timeline-v2",
        "SNAP-p-snapshot-timeline-v3",
    ]
    assert len({s.snapshot_id for s in ctx_v3.snapshots}) == 3
    assert all(s.project_id == ctx.project_id for s in ctx_v3.snapshots)
    assert ctx_v3.snapshots[0].model_dump() == v1_dump
    assert ctx_v3.snapshots[1].model_dump() == v2_dump
    assert v2_snapshot_dump == ctx_v2.snapshots[-1].model_dump()
    assert [s.version for s in ctx_v3.snapshots] == sorted(
        s.version for s in ctx_v3.snapshots
    )


async def test_different_projects_keep_separate_snapshot_histories() -> None:
    alpha = await _initial_project(
        project_id="p-alpha",
        project_name="Alpha Project",
    )
    beta = await _initial_project(
        project_id="p-beta",
        project_name="Beta Project",
        raw_text=(
            "Build a booking portal for clients. "
            "Clients must be able to reserve appointments."
        ),
        items=[
            {
                "requirement_id": "REQ-01",
                "title": "Booking portal",
                "description": "Build a booking portal for clients.",
                "category": "deliverable",
                "source_quote": "booking portal",
                "state": "Confirmed",
                "depends_on": [],
                "ambiguous_terms": [],
            },
            {
                "requirement_id": "REQ-02",
                "title": "Appointment reservation",
                "description": "Clients must be able to reserve appointments.",
                "category": "functional",
                "source_quote": "reserve appointments",
                "state": "Confirmed",
                "depends_on": [],
                "ambiguous_terms": [],
            },
        ],
    )
    beta_before = [s.model_dump() for s in beta.project_context.snapshots]
    alpha_ids = {s.snapshot_id for s in alpha.project_context.snapshots}
    beta_ids = {s.snapshot_id for s in beta.project_context.snapshots}

    assert alpha.project_context.project_id == "p-alpha"
    assert beta.project_context.project_id == "p-beta"
    assert alpha.project_context.snapshots
    assert beta.project_context.snapshots
    assert all(s.project_id == "p-alpha" for s in alpha.project_context.snapshots)
    assert all(s.project_id == "p-beta" for s in beta.project_context.snapshots)
    assert alpha_ids.isdisjoint(beta_ids)
    assert {r.requirement_id for r in alpha.project_context.requirements} == {
        "REQ-01",
        "REQ-02",
    }
    assert {r.requirement_id for r in beta.project_context.requirements} == {
        "REQ-01",
        "REQ-02",
    }
    assert [r.title for r in alpha.project_context.requirements] == [
        "Online storefront",
        "Product browsing",
    ]
    assert [r.title for r in beta.project_context.requirements] == [
        "Booking portal",
        "Appointment reservation",
    ]
    assert [s.model_dump() for s in beta.project_context.snapshots] == beta_before
