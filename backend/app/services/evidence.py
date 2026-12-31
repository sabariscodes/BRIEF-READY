from __future__ import annotations

import re
from app.models.schemas import (
    RawClientInput,
    RequirementNode,
    SharedProjectContext,
    ValidationIssue,
)

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_for_match(text: str) -> str:
    """Normalize whitespace, smart punctuation, and casing for deterministic quote matching."""
    cleaned = (
        text.replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2013", "-")
        .replace("\u2014", "-")
    )
    return _WHITESPACE_RE.sub(" ", cleaned).strip().casefold()


def verify_quote_against_text(source_quote: str, source_text: str) -> tuple[bool, str | None]:
    """Deterministically verify whether source_quote appears verbatim (normalized) in source_text."""
    norm_quote = normalize_for_match(source_quote)
    if not norm_quote:
        return (
            False,
            "Unsupported AI claim: missing verbatim source quote; flagged for human review.",
        )
    norm_source = normalize_for_match(source_text)
    if norm_quote in norm_source:
        return True, None
    return (
        False,
        "Unsupported AI claim: source_quote not found verbatim in original client text; flagged for review.",
    )


def verify_requirement_evidence(
    req: RequirementNode,
    raw_inputs: list[RawClientInput],
) -> RequirementNode:
    """Verify a requirement's source_quote against its linked raw input (or any stored input)."""
    if req.state == "Missing" and not req.source_quote.strip():
        # Missing requirements are legitimately omitted by the client; they are unapproved until resolved.
        return req.model_copy(
            update={
                "quote_verified": False,
                "review_flagged": True,
                "verification_note": "Omitted in original client text (Missing requirement); requires client confirmation.",
            }
        )

    input_map = {inp.input_id: inp.text for inp in raw_inputs}
    target_text = input_map.get(req.source_input_id)

    verified = False
    note: str | None = None
    if target_text is not None:
        verified, note = verify_quote_against_text(req.source_quote, target_text)
    if not verified and raw_inputs:
        for inp in raw_inputs:
            ok, _ = verify_quote_against_text(req.source_quote, inp.text)
            if ok:
                verified = True
                note = None
                break
        if not verified and note is None:
            note = "Unsupported AI claim: no matching source input text found for quote verification."

    return req.model_copy(
        update={
            "quote_verified": verified,
            "review_flagged": not verified,
            "verification_note": note,
        }
    )


def verify_all_quotes(context: SharedProjectContext) -> tuple[list[RequirementNode], list[ValidationIssue]]:
    """Run deterministic quote verification across all requirements in a SharedProjectContext."""
    updated: list[RequirementNode] = []
    issues: list[ValidationIssue] = []

    for req in context.requirements:
        checked = verify_requirement_evidence(req, context.raw_inputs)
        updated.append(checked)
        if not checked.quote_verified and checked.state != "Missing":
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="UNVERIFIED_SOURCE_QUOTE",
                    requirement_id=checked.requirement_id,
                    message=checked.verification_note or "Source quote failed verbatim check.",
                )
            )
    return updated, issues
