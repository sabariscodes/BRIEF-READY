from __future__ import annotations

from typing import Any
from app.core.exceptions import BriefReadyError
from app.llm.gemini_client import LLMClientProtocol
from app.models.schemas import (
    AlternativeComparison,
    DecisionComparison,
    DecisionWeights,
    InterpretationRecord,
    ReadingOption,
    RequirementNode,
    SharedProjectContext,
)
from app.services.graph_engine import compute_priority_metrics

_CRITERIA_KEYS = (
    "requirement_alignment",
    "technical_feasibility",
    "user_experience",
    "dependency_impact",
    "scalability",
)


def _clamp_score(val: Any, default: float = 6.5) -> float:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return default
    return round(min(10.0, max(0.0, num)), 2)


def _str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(x).strip() for x in value if str(x).strip()]


def _parse_reading_option(label: str, raw: dict[str, Any]) -> ReadingOption:
    return ReadingOption(
        label=label,  # type: ignore[arg-type]
        interpretation_title=str(raw.get("interpretation_title") or f"Reading {label}").strip(),
        summary=str(raw.get("summary") or "").strip(),
        implied_functionality=_str_list(raw.get("implied_functionality")),
        scope_inclusions=_str_list(raw.get("scope_inclusions")),
        scope_exclusions=_str_list(raw.get("scope_exclusions")),
        dependencies=_str_list(raw.get("dependencies")),
        assumptions=_str_list(raw.get("assumptions")),
    )


def evaluate_alternatives_deterministic(
    interp: InterpretationRecord,
    raw_a: dict[str, Any] | None,
    raw_b: dict[str, Any] | None,
    weights: DecisionWeights,
    advisory_rec: str | None = None,
    advisory_rat: str | None = None,
) -> DecisionComparison:
    """Compute weighted trade-off evaluation using normalized weights + graph metrics."""
    w = weights.normalized()

    def build_alt(opt_key: str, opt_label: str, raw: dict[str, Any] | None, scr_delta: int, tbl_delta: int) -> AlternativeComparison:
        raw_scores = (raw or {}).get("scores")
        if not isinstance(raw_scores, dict):
            raw_scores = {}
        # Deterministic graph penalties/bonuses blended with qualitative inputs
        base_dep_score = max(2.5, round(10.0 - (scr_delta + tbl_delta) * 0.45, 2))
        scores = {
            "requirement_alignment": _clamp_score(raw_scores.get("requirement_alignment"), 7.5),
            "technical_feasibility": _clamp_score(raw_scores.get("technical_feasibility"), base_dep_score),
            "user_experience": _clamp_score(raw_scores.get("user_experience"), 7.5),
            "dependency_impact": _clamp_score(raw_scores.get("dependency_impact"), base_dep_score),
            "scalability": _clamp_score(raw_scores.get("scalability"), 6.5 if opt_key == "Reading A" else 8.5),
        }
        weighted = round(sum(scores[k] * w[k] for k in _CRITERIA_KEYS), 2)
        return AlternativeComparison(
            option_key=opt_key,
            option_label=opt_label,
            scores=scores,
            weighted_score=weighted,
            trade_off_explanation=str(
                (raw or {}).get("trade_off_explanation")
                or f"{opt_label}: +{scr_delta} screens, +{tbl_delta} DB tables from requirement graph."
            ),
            risks=_str_list((raw or {}).get("risks")),
            benefits=_str_list((raw or {}).get("benefits")),
        )

    alt_a = build_alt(
        "Reading A",
        interp.reading_a.interpretation_title,
        raw_a,
        interp.scope_strip.reading_a_screens,
        interp.scope_strip.reading_a_tables,
    )
    alt_b = build_alt(
        "Reading B",
        interp.reading_b.interpretation_title,
        raw_b,
        interp.scope_strip.reading_b_screens,
        interp.scope_strip.reading_b_tables,
    )

    # Combined "Select Both" option computed deterministically
    both_scores = {
        k: round((alt_a.scores[k] + alt_b.scores[k]) / 2.0 - (0.8 if k in ("technical_feasibility", "dependency_impact") else 0.0), 2)
        for k in _CRITERIA_KEYS
    }
    both_scores = {k: _clamp_score(v) for k, v in both_scores.items()}
    both_weighted = round(sum(both_scores[k] * w[k] for k in _CRITERIA_KEYS), 2)
    alt_both = AlternativeComparison(
        option_key="Select Both",
        option_label="Support Both Readings (Dual Mode)",
        scores=both_scores,
        weighted_score=both_weighted,
        trade_off_explanation=(
            "Supports both user paths, increasing UI and test surface across "
            f"{max(interp.scope_strip.reading_a_screens, interp.scope_strip.reading_b_screens) + 1} screens."
        ),
        risks=["Highest implementation effort and expanded QA test matrix."],
        benefits=["Covers both minimal and full-featured user expectations."],
    )

    alts = [alt_a, alt_b, alt_both]
    top_alt = max([alt_a, alt_b], key=lambda x: x.weighted_score)
    rec = advisory_rec or (
        "Clarify with Client First"
        if interp.scope_strip.priority_score_p >= 0.70 and abs(alt_a.weighted_score - alt_b.weighted_score) < 0.7
        else top_alt.option_key
    )
    rat = advisory_rat or (
        f"Advisory only — initial heuristic, not empirically validated "
        f"(Priority P={interp.scope_strip.priority_score_p:.2f}, "
        f"B={interp.scope_strip.blocking_impact_b:.2f}, D={interp.scope_strip.scope_divergence_d:.2f}): "
        f"{top_alt.option_key} scores {top_alt.weighted_score}/10 under current weights; human decision required."
    )

    return DecisionComparison(
        requirement_id=interp.requirement_id,
        interpretation_id=interp.interpretation_id,
        priority_score=interp.scope_strip.priority_score_p,
        blocking_impact_b=interp.scope_strip.blocking_impact_b,
        scope_divergence_d=interp.scope_strip.scope_divergence_d,
        weights_used=w,
        alternatives=alts,
        advisory_recommendation=rec,
        advisory_rationale=rat,
    )


async def generate_interpretation_for_requirement(
    context: SharedProjectContext,
    requirement: RequirementNode,
    llm: LLMClientProtocol,
) -> tuple[InterpretationRecord, dict[str, Any], dict[str, Any], str | None, str | None]:
    """Module 2: Generate Reading A & Reading B and attach deterministic graph ScopeStrip."""
    provider = getattr(llm, "provider_name", "AI")
    raw = await llm.generate_two_readings(requirement, context.requirements)
    raw_a = raw.get("reading_a")
    raw_b = raw.get("reading_b")
    if not isinstance(raw_a, dict) or not isinstance(raw_b, dict):
        raise BriefReadyError(
            code="GROQ_SCHEMA_ERROR" if provider == "Groq" else "GEMINI_SCHEMA_ERROR",
            message=f"{provider} response missing 'reading_a' or 'reading_b' objects.",
            status_code=502,
        )

    opt_a = _parse_reading_option("A", raw_a)
    opt_b = _parse_reading_option("B", raw_b)
    opt_a, opt_b, strip = compute_priority_metrics(
        requirement.requirement_id, opt_a, opt_b, context.requirements
    )
    if (
        strip.scope_divergence_d == 0.0
        and opt_a.interpretation_title.strip().casefold()
        == opt_b.interpretation_title.strip().casefold()
    ):
        opt_b = opt_b.model_copy(
            update={
                "assumptions": [
                    *opt_b.assumptions,
                    "LOW_READING_DIVERGENCE: Reading A and Reading B appear nearly identical; clarify distinct scope alternatives with the client.",
                ]
            }
        )

    existing = next((i for i in context.interpretations if i.requirement_id == requirement.requirement_id), None)
    interp_id = existing.interpretation_id if existing else f"INT-{len(context.interpretations) + 1:02d}"

    interp = InterpretationRecord(
        interpretation_id=interp_id,
        requirement_id=requirement.requirement_id,
        source_statement=requirement.source_quote or requirement.description,
        reading_a=opt_a,
        reading_b=opt_b,
        scope_strip=strip,
        review_status="Pending",
        source_context_version=context.version,
        source_requirement_versions={
            r.requirement_id: r.version for r in context.requirements
        },
    )
    advisory_rec = raw.get("advisory_recommendation")
    advisory_rat = raw.get("advisory_rationale")
    return (
        interp,
        raw_a,
        raw_b,
        str(advisory_rec) if advisory_rec is not None else None,
        str(advisory_rat) if advisory_rat is not None else None,
    )
