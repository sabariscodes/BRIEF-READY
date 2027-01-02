from __future__ import annotations

import re
from typing import Any
from app.core.exceptions import BriefReadyError
from app.llm.gemini_client import LLMClientProtocol
from app.models.schemas import (
    ActivityEntry,
    AnalyzeRequest,
    AnalyzeResponse,
    RawClientInput,
    RequirementCategory,
    RequirementNode,
    RequirementRevision,
    RequirementState,
    SharedProjectContext,
    utc_now_iso,
)
from app.services.evidence import verify_requirement_evidence
from app.services.graph_engine import validate_dependency_graph
from app.services.metrics import build_snapshot, compute_assumption_meter, compute_bqs
from app.services.requirement_integrity import (
    append_additional_evidence,
    find_suppressing_overlap,
    requirement_tokens,
    sanitize_new_requirement_dependencies,
)

_VALID_CATEGORIES: set[str] = {
    "functional",
    "non_functional",
    "role",
    "constraint",
    "deadline",
    "deliverable",
}
_VALID_STATES: set[str] = {"Confirmed", "Unclear", "Missing", "Conflict"}

_AMBIGUOUS_TERM_RE = re.compile(
    r"\b(simple|easy|modern|fast|quick|quickly|secure|scalable|intuitive|"
    r"user[- ]friendly|seamless|flexible|robust|clean|nice|efficient|"
    r"reliable|smart|minimal|lightweight|basic|advanced|asap|soon|smooth|"
    r"affordable|cheap|reasonable|standard|professional)\b",
    re.IGNORECASE,
)

_QUANTIFIED_CRITERIA_RE = re.compile(
    r"\b(same[-\s]?day|next[-\s]?day|24/7|"
    r"\d+\s*(?:business\s+)?(?:ms|s|sec|seconds?|min|minutes?|hr|hours?|days?|weeks?|months?|%|mb|gb|users?|concurrent)|"
    r"pci[- ]?dss|hipaa|gdpr|wcag|aes[- ]?\d+|tls\s*1\.\d)\b",
    re.IGNORECASE,
)


def _enforce_classification_rules(node: RequirementNode) -> tuple[RequirementNode, str]:
    """Deterministic Python guardrail: never leave vague or unverified items marked Confirmed."""
    if node.state == "Missing":
        return node, "M1 extraction — Missing (omitted in client request)"

    # Merge LLM-reported ambiguous terms with deterministic scan of quote & title (deduplicated)
    seen: set[str] = set()
    merged_terms: list[str] = []
    for term in [
        *node.ambiguous_terms,
        *_AMBIGUOUS_TERM_RE.findall(node.source_quote),
        *_AMBIGUOUS_TERM_RE.findall(node.title),
    ]:
        clean = term.strip()
        low = clean.casefold()
        if clean and low not in seen:
            seen.add(low)
            merged_terms.append(clean)

    reason = "M1 intake extraction"
    updates: dict[str, Any] = {}
    if merged_terms != node.ambiguous_terms:
        updates["ambiguous_terms"] = merged_terms

    is_quantified = bool(_QUANTIFIED_CRITERIA_RE.search(f"{node.source_quote}"))

    if node.state == "Confirmed":
        if not node.quote_verified:
            updates["state"] = "Unclear"
            reason = "M1 extraction — flagged Unclear (missing verified source quote)"
        elif merged_terms and not is_quantified:
            updates["state"] = "Unclear"
            updates["verification_note"] = (
                f"Flagged Unclear: unquantified term(s) ({', '.join(merged_terms)}) need concrete criteria."
            )
            reason = f"M1 extraction — flagged Unclear ({', '.join(merged_terms)})"

    if updates:
        return node.model_copy(update=updates), reason
    return node, reason


def _infer_base_footprint(category: RequirementCategory, description: str) -> tuple[int, int]:
    low = description.casefold()
    if category in ("role", "constraint", "deadline", "deliverable"):
        return 0, 0
    if category == "non_functional":
        return 0, 0
    screens = 1
    tables = 1 if any(w in low for w in ("store", "save", "database", "account", "order", "product")) else 0
    return screens, tables


async def run_m1_classification(
    req: AnalyzeRequest,
    llm: LLMClientProtocol,
) -> AnalyzeResponse:
    """Module 1: Extract requirements via configured LLM provider, verify quotes & graph in Python."""
    provider = getattr(llm, "provider_name", "AI")
    raw_result: dict[str, Any] = await llm.extract_requirements(req.raw_text)
    raw_items = raw_result.get("requirements")
    if not isinstance(raw_items, list):
        raise BriefReadyError(
            code="GROQ_SCHEMA_ERROR" if provider == "Groq" else "GEMINI_SCHEMA_ERROR",
            message=f"{provider} response missing 'requirements' array.",
            status_code=502,
        )

    existing_ctx = req.existing_context
    input_num = (len(existing_ctx.raw_inputs) + 1) if existing_ctx else 1
    input_id = f"IN-{input_num:02d}"
    raw_input = RawClientInput(input_id=input_id, kind="intake", text=req.raw_text)

    existing_reqs = list(existing_ctx.requirements) if existing_ctx else []
    used_ids = {r.requirement_id for r in existing_reqs}
    next_seq = len(existing_reqs) + 1

    def alloc_id(candidate: Any) -> str:
        nonlocal next_seq
        if isinstance(candidate, str) and candidate.strip() and candidate.strip() not in used_ids:
            val = candidate.strip()
            used_ids.add(val)
            return val
        while f"REQ-{next_seq:02d}" in used_ids:
            next_seq += 1
        val = f"REQ-{next_seq:02d}"
        used_ids.add(val)
        next_seq += 1
        return val

    extracted_nodes: list[RequirementNode] = []
    warnings: list[str] = []

    item_entries: list[tuple[dict[str, Any], str]] = []
    raw_id_remap: dict[str, str] = {}
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        raw_candidate_id = item.get("requirement_id")
        rid = alloc_id(raw_candidate_id)
        if isinstance(raw_candidate_id, str) and raw_candidate_id.strip():
            raw_id_remap.setdefault(raw_candidate_id.strip(), rid)
        item_entries.append((item, rid))

    for item, rid in item_entries:
        title = str(item.get("title") or f"Requirement {rid}").strip()
        desc = str(item.get("description") or title).strip()
        cat_raw = str(item.get("category") or "functional").strip().lower()
        cat: RequirementCategory = cat_raw if cat_raw in _VALID_CATEGORIES else "functional"  # type: ignore[assignment]
        state_raw = str(item.get("state") or "Unclear").strip()
        state: RequirementState = state_raw if state_raw in _VALID_STATES else "Unclear"  # type: ignore[assignment]
        source_quote = str(item.get("source_quote") or "").strip()
        raw_deps = item.get("depends_on")
        deps = (
            [
                raw_id_remap.get(str(d).strip(), str(d).strip())
                for d in raw_deps
                if str(d).strip()
            ]
            if isinstance(raw_deps, list)
            else []
        )
        raw_amb_terms = item.get("ambiguous_terms")
        amb_terms = (
            [str(t).strip() for t in raw_amb_terms if str(t).strip()]
            if isinstance(raw_amb_terms, list)
            else []
        )

        scr, tbl = _infer_base_footprint(cat, desc)
        node = RequirementNode(
            requirement_id=rid,
            title=title,
            description=desc,
            category=cat,
            source_quote=source_quote,
            source_input_id=input_id,
            state=state,
            approval_status="Pending",  # Invariant: AI never auto-approves
            depends_on=deps,
            implied_screens=scr,
            implied_tables=tbl,
            version=1,
            ambiguous_terms=amb_terms,
        )
        verified_node = verify_requirement_evidence(node, [raw_input])
        verified_node, change_reason = _enforce_classification_rules(verified_node)
        rev = RequirementRevision(
            version=1,
            title=verified_node.title,
            description=verified_node.description,
            state=verified_node.state,
            approval_status=verified_node.approval_status,
            source_quote=verified_node.source_quote,
            quote_verified=verified_node.quote_verified,
            change_reason=change_reason,
        )
        verified_node = verified_node.model_copy(update={"history": [rev]})
        extracted_nodes.append(verified_node)

    accepted_nodes: list[RequirementNode] = []
    updated_existing_reqs = list(existing_reqs)
    duplicate_pool: list[RequirementNode] = [*updated_existing_reqs]
    duplicate_warnings: list[str] = []
    unrelated_missing_warnings: list[str] = []
    suppressed_id_map: dict[str, str] = {}
    followup_text_tokens = requirement_tokens(req.raw_text) if existing_ctx else set()
    for node in extracted_nodes:
        overlap = find_suppressing_overlap(node, duplicate_pool)
        if overlap is not None:
            matched = next(
                (r for r in duplicate_pool if r.requirement_id == overlap.duplicate_of),
                None,
            )
            # Keep distinct Missing constraints/roles during initial intake (e.g. Missing
            # 'Payment gateway provider' [constraint] vs Unclear 'Secure payments' [non_functional])
            # while still suppressing exact duplicates and re-emitted Missing items on follow-up.
            if (
                existing_ctx is None
                and node.state == "Missing"
                and matched is not None
                and matched.state != "Missing"
                and node.category != matched.category
                and overlap.kind != "exact"
                and not overlap.same_source_quote
            ):
                overlap = None
        if overlap is not None:
            suppressed_id_map[node.requirement_id] = overlap.duplicate_of
            matched = next(
                (r for r in duplicate_pool if r.requirement_id == overlap.duplicate_of),
                None,
            )
            matched_title = matched.title if matched else overlap.duplicate_of
            missing_note = (
                "; existing Missing requirement was not regenerated"
                if matched is not None and matched.state == "Missing"
                else ""
            )
            evidence_note = ""
            if matched is not None:
                updated_target, evidence_added = append_additional_evidence(matched, node)
                if evidence_added:
                    if any(
                        r.requirement_id == updated_target.requirement_id
                        for r in updated_existing_reqs
                    ):
                        updated_existing_reqs = [
                            updated_target
                            if r.requirement_id == updated_target.requirement_id
                            else r
                            for r in updated_existing_reqs
                        ]
                    else:
                        accepted_nodes = [
                            updated_target
                            if r.requirement_id == updated_target.requirement_id
                            else r
                            for r in accepted_nodes
                        ]
                    duplicate_pool = [
                        updated_target
                        if r.requirement_id == updated_target.requirement_id
                        else r
                        for r in duplicate_pool
                    ]
                    evidence_note = (
                        f"; additional evidence recorded against {updated_target.requirement_id}"
                    )
            duplicate_warnings.append(
                f"[DUPLICATE_REQUIREMENT_SUPPRESSED] Proposed {node.requirement_id} "
                f"('{node.title}') duplicates {overlap.duplicate_of} ('{matched_title}') and was not "
                f"added as a separate requirement{missing_note}{evidence_note}."
            )
            continue
        if existing_ctx is not None and node.state == "Missing":
            candidate_title_tokens = requirement_tokens(node.title)
            candidate_context_tokens = requirement_tokens(
                f"{node.title} {node.description}"
            )
            if (
                not (candidate_title_tokens & followup_text_tokens)
                or len(candidate_context_tokens & followup_text_tokens) < 2
            ):
                unrelated_missing_warnings.append(
                    f"[UNRELATED_MISSING_REQUIREMENT_SUPPRESSED] Proposed "
                    f"{node.requirement_id} ('{node.title}') is a generic Missing requirement "
                    "not grounded in the follow-up text and was not added."
                )
                continue
        accepted_nodes.append(node)
        duplicate_pool.append(node)
    if suppressed_id_map:
        remapped_nodes: list[RequirementNode] = []
        for node in accepted_nodes:
            mapped_dependencies = [
                suppressed_id_map.get(dep, dep) for dep in node.depends_on
            ]
            if mapped_dependencies != node.depends_on:
                node = node.model_copy(update={"depends_on": mapped_dependencies})
            remapped_nodes.append(node)
        accepted_nodes = remapped_nodes
    extracted_nodes = accepted_nodes
    existing_reqs = updated_existing_reqs

    extracted_nodes, dependency_warnings = sanitize_new_requirement_dependencies(
        extracted_nodes, existing_reqs
    )
    warnings.extend(duplicate_warnings)
    warnings.extend(unrelated_missing_warnings)
    warnings.extend(dependency_warnings)

    all_reqs = existing_reqs + extracted_nodes
    graph_issues = validate_dependency_graph(all_reqs)
    for issue in graph_issues:
        warnings.append(f"[{issue.code}] {issue.message}")

    unverified_count = sum(
        1 for r in extracted_nodes if not r.quote_verified and r.state != "Missing"
    )
    if unverified_count:
        warnings.append(
            f"{unverified_count} extracted requirement(s) lacked verbatim quotes and were flagged for review."
        )

    integrity_suffix = ""
    integrity_parts: list[str] = []
    if duplicate_warnings:
        integrity_parts.append(f"Suppressed {len(duplicate_warnings)} duplicate candidate(s)")
    if unrelated_missing_warnings:
        integrity_parts.append(
            f"suppressed {len(unrelated_missing_warnings)} unrelated Missing candidate(s)"
        )
    if dependency_warnings:
        integrity_parts.append(
            f"pruned {len(dependency_warnings)} unjustified dependency edge(s)"
        )
    if integrity_parts:
        integrity_suffix = " " + "; ".join(integrity_parts) + "; see warnings."

    now = utc_now_iso()
    if existing_ctx:
        ctx = existing_ctx.model_copy(
            update={
                "updated_at": now,
                "raw_inputs": [*existing_ctx.raw_inputs, raw_input],
                "requirements": all_reqs,
                "activity_log": [
                    *existing_ctx.activity_log,
                    ActivityEntry(
                        activity_id=f"ACT-{len(existing_ctx.activity_log) + 1:03d}",
                        module="M1 Classification",
                        summary=(
                            f"Extracted {len(extracted_nodes)} requirements from {input_id} "
                            f"({unverified_count} unverified quotes flagged).{integrity_suffix}"
                        ),
                        actor=f"{provider} + Python Verifier",
                    ),
                ],
            }
        )
    else:
        ctx = SharedProjectContext(
            project_id=req.project_id,
            name=req.project_name,
            client_name=req.client_name,
            version=1,
            is_demo=False,
            raw_inputs=[raw_input],
            requirements=all_reqs,
            activity_log=[
                ActivityEntry(
                    activity_id="ACT-001",
                    module="M1 Classification",
                    summary=(
                        f"Initialized project with {len(extracted_nodes)} extracted requirements "
                        f"({unverified_count} quote warnings).{integrity_suffix}"
                    ),
                    actor=f"{provider} + Python Verifier",
                )
            ],
        )

    if existing_ctx is None:
        snapshot = build_snapshot(
            ctx,
            trigger_action="M1_ANALYZE",
            summary=f"Initial M1 extraction ({len(extracted_nodes)} items, {unverified_count} unverified).",
        )
        ctx = ctx.model_copy(update={"snapshots": [*ctx.snapshots, snapshot]})

    return AnalyzeResponse(
        project_context=ctx,
        extracted_count=len(extracted_nodes),
        unverified_quote_count=unverified_count,
        warnings=warnings,
        bqs=compute_bqs(ctx),
        assumption_meter=compute_assumption_meter(ctx),
    )
