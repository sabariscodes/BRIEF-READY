from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from app.models.schemas import RequirementNode

_WS_RE = re.compile(r"\s+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

_FILLER_TOKENS = frozenset(
    {
        "a",
        "an",
        "the",
        "for",
        "of",
        "to",
        "in",
        "on",
        "with",
        "and",
        "or",
        "via",
        "by",
        "option",
        "options",
        "feature",
        "features",
        "functionality",
        "function",
        "requirement",
        "system",
        "app",
        "application",
        "using",
        "allow",
        "allows",
        "enable",
        "enables",
        "support",
        "supports",
        "please",
        "should",
        "must",
        "can",
        "could",
        "would",
        "will",
        "shall",
        "may",
        "might",
        "be",
        "is",
        "are",
        "was",
        "were",
        "has",
        "have",
        "had",
        "able",
        "need",
        "needs",
        "needed",
        "require",
        "requires",
        "required",
        "include",
        "includes",
        "including",
        "provide",
        "provides",
        "let",
        "lets",
        "make",
        "makes",
        "website",
        "site",
        "platform",
        "solution",
        "vs",
        "versus",
        "as",
        "out",
        "rules",
        "rule",
        "management",
        "target",
        "details",
        "detail",
        "configuration",
        "config",
        "setup",
        "implementation",
        "planning",
        "strategy",
        "framework",
        "guidelines",
        "guideline",
        "policy",
        "policies",
        "environment",
        "handling",
        "online",
        "service",
        "services",
        "suitable",
        "role",
        "roles",
        "definition",
        "definitions",
        "manage",
        "manages",
        "managing",
        "their",
        "including",
        "omitted",
        "missing",
        "requirements",
    }
)

_TOKEN_SYNONYMS = {
    "buying": "buy",
    "bought": "buy",
    "purchases": "purchase",
    "purchasing": "purchase",
    "purchased": "purchase",
    "carts": "cart",
    "items": "item",
    "orders": "order",
    "payments": "payment",
    "accounts": "account",
    "customers": "customer",
    "users": "user",
    "deliveries": "delivery",
    "products": "product",
    "receipts": "receipt",
    "refunds": "refund",
    "roles": "role",
    "screens": "screen",
    "tables": "table",
    "browsing": "browse",
    "browsed": "browse",
    "browses": "browse",
    "authentications": "authentication",
    "authenticate": "authentication",
    "authenticates": "authentication",
    "login": "authentication",
    "logins": "authentication",
    "sign": "authentication",
    "signs": "authentication",
    "signed": "authentication",
    "signing": "authentication",
    "signin": "authentication",
    "signins": "authentication",
    "signup": "account",
    "signups": "account",
    "gateways": "gateway",
    "integrations": "integration",
    "hosting": "host",
    "hosts": "host",
    "hosted": "host",
    "deployment": "deployment",
    "deployments": "deployment",
    "deploy": "deployment",
    "deploys": "deployment",
    "infrastructures": "infrastructure",
    "register": "account",
    "registers": "account",
    "registration": "account",
    "registrations": "account",
    "signup": "account",
    "signups": "account",
    "integrate": "integration",
    "integrates": "integration",
    "integrated": "integration",
    "integrating": "integration",
    "retain": "retention",
    "retains": "retention",
    "retained": "retention",
    "retaining": "retention",
    "transactions": "transaction",
    "constraints": "constraint",
    "catalogue": "catalog",
    "catalogues": "catalog",
    "administrator": "admin",
    "administrators": "admin",
    "permissions": "permission",
}

_ACCOUNT_CORE = frozenset(
    {
        "account",
        "authentication",
        "login",
        "sign",
        "register",
        "registration",
        "signup",
        "password",
        "credential",
        "credentials",
        "profile",
        "guest",
        "identity",
        "access",
    }
)
_ACCOUNT_FAMILY = _ACCOUNT_CORE | frozenset({"checkout", "user", "customer"})

_HOSTING_CORE = frozenset(
    {
        "host",
        "cloud",
        "infrastructure",
        "deployment",
        "deploy",
        "server",
        "cdn",
        "dns",
    }
)
_HOSTING_FAMILY = _HOSTING_CORE | frozenset(
    {"environment", "platform", "target", "scaling", "container", "cluster"}
)

_PAYMENT_CORE = frozenset(
    {
        "payment",
        "gateway",
        "transaction",
        "processor",
        "provider",
        "billing",
        "invoice",
        "card",
    }
)
_PAYMENT_FAMILY = _PAYMENT_CORE | frozenset(
    {"integration", "stripe", "razorpay", "paypal", "checkout"}
)

_ADMIN_CORE = frozenset({"admin", "refund"})
_ADMIN_FAMILY = _ADMIN_CORE | frozenset(
    {"order", "workflow", "role", "permission", "permissions", "moderation", "inventory"}
)

_DELIVERY_CORE = frozenset({"delivery", "shipping", "fulfillment", "logistics"})
_DELIVERY_FAMILY = _DELIVERY_CORE | frozenset(
    {"region", "regions", "rate", "rates", "calculation", "address", "addresses"}
)

_RETENTION_CORE = frozenset({"data", "retention", "lifecycle"})
_RETENTION_FAMILY = _RETENTION_CORE

_BROWSE_CORE = frozenset({"browse", "catalog", "product"})
_BROWSE_FAMILY = _BROWSE_CORE | frozenset({"customer"})

_TOPIC_FAMILIES: tuple[tuple[str, frozenset[str], frozenset[str]], ...] = (
    ("account", _ACCOUNT_CORE, _ACCOUNT_FAMILY),
    ("hosting", _HOSTING_CORE, _HOSTING_FAMILY),
    ("payment", _PAYMENT_CORE, _PAYMENT_FAMILY),
    ("admin", _ADMIN_CORE, _ADMIN_FAMILY),
    ("delivery", _DELIVERY_CORE, _DELIVERY_FAMILY),
    ("retention", _RETENTION_CORE, _RETENTION_FAMILY),
    ("browse", _BROWSE_CORE, _BROWSE_FAMILY),
)

_DIRECT_PURCHASE_RE = re.compile(
    r"\b(?:buy\s*now|direct(?:ly)?\s+purchas\w*|direct\s+buy|direct\s+checkout|"
    r"one[-\s]?click\s+(?:buy|purchase|checkout)|skip\s+(?:the\s+)?cart|"
    r"without\s+(?:a\s+|the\s+)?cart|bypass\s+(?:the\s+)?cart)\b",
    re.IGNORECASE,
)

_CART_RE = re.compile(r"\bcart\b", re.IGNORECASE)

_CART_NEGATION_RE = re.compile(
    r"\b(?:skip|bypass|without|no|disable|disabled|instead\s+of|rather\s+than)\b"
    r"[^.\n]{0,40}\bcart\b"
    r"|\bcart\b[^.\n]{0,40}\b(?:not\s+(?:needed|required|used)|disabled|removed|skipped|bypassed)\b",
    re.IGNORECASE,
)

_DUPLICATE_SUPPRESS_SIMILARITY = 0.85
_TOPIC_MATCH_MIN_SCORE = 0.6


@dataclass(frozen=True)
class RequirementOverlap:
    requirement_id: str
    duplicate_of: str
    kind: Literal["exact", "overlap"]
    similarity: float
    reason: str
    same_source_quote: bool
    topic_score: float = 0.0
    matched_core_tokens: int = 0
    existing_topic_count: int = 1


def normalize_requirement_text(value: str) -> str:
    if not value:
        return ""
    cleaned = (
        value.replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .casefold()
    )
    cleaned = _NON_ALNUM_RE.sub(" ", cleaned)
    return _WS_RE.sub(" ", cleaned).strip()


def requirement_tokens(text: str) -> set[str]:
    normalized = normalize_requirement_text(text)
    tokens: set[str] = set()
    for word in normalized.split():
        canonical = _TOKEN_SYNONYMS.get(word, word)
        if canonical and canonical not in _FILLER_TOKENS:
            tokens.add(canonical)
    return tokens


def _token_similarity(
    tokens_a: set[str], tokens_b: set[str]
) -> tuple[float, float]:
    if not tokens_a or not tokens_b:
        return 0.0, 0.0
    intersection = len(tokens_a & tokens_b)
    if intersection == 0:
        return 0.0, 0.0
    union = len(tokens_a | tokens_b)
    jaccard = round(intersection / union, 4)
    containment = round(intersection / min(len(tokens_a), len(tokens_b)), 4)
    return jaccard, containment


def _finding_rank(
    finding: RequirementOverlap,
) -> tuple[int, float, int, float, int, int]:
    return (
        1 if finding.kind == "exact" else 0,
        finding.similarity,
        1 if finding.same_source_quote else 0,
        finding.topic_score,
        finding.matched_core_tokens,
        -finding.existing_topic_count,
    )


def _requirement_context_tokens(requirement: RequirementNode) -> set[str]:
    return requirement_tokens(
        " ".join([requirement.title, requirement.description, requirement.source_quote])
    )


def _topic_labels(tokens: set[str]) -> set[str]:
    return {
        label
        for label, core, _family in _TOPIC_FAMILIES
        if tokens & core
    }


def _topic_family_tokens(labels: set[str]) -> set[str]:
    family_tokens: set[str] = set()
    for label, core, family in _TOPIC_FAMILIES:
        if label in labels:
            family_tokens.update(core)
            family_tokens.update(family)
    return family_tokens


def _topic_core_tokens(tokens: set[str], labels: set[str]) -> set[str]:
    core_tokens: set[str] = set()
    for label, core, _family in _TOPIC_FAMILIES:
        if label in labels:
            core_tokens.update(core)
    return tokens & core_tokens


def _topic_match_details(
    candidate: RequirementNode, existing: RequirementNode
) -> tuple[str, float, int, int] | None:
    existing_context = _requirement_context_tokens(existing)
    if not existing_context:
        return None
    existing_labels = _topic_labels(existing_context)
    if not existing_labels:
        return None

    existing_title_tokens = requirement_tokens(existing.title)
    existing_primary_labels = _topic_labels(existing_title_tokens) or existing_labels
    candidate_title_tokens = requirement_tokens(candidate.title)
    candidate_context_tokens = _requirement_context_tokens(candidate)
    candidate_scope_labels = _topic_labels(candidate_context_tokens)
    if not candidate_scope_labels:
        return None
    if not candidate_scope_labels.issubset(existing_primary_labels):
        return None
    if (
        len(existing_primary_labels) > 1
        and candidate_scope_labels != existing_primary_labels
    ):
        return None

    allowed = existing_context | _topic_family_tokens(candidate_scope_labels)
    existing_core = _topic_core_tokens(existing_context, existing_labels)

    best: tuple[float, int, str] | None = None
    for tokens in (candidate_title_tokens, candidate_context_tokens):
        if not tokens:
            continue
        if not tokens.issubset(allowed):
            continue
        representation_labels = _topic_labels(tokens)
        if not representation_labels:
            continue
        if not representation_labels.issubset(existing_primary_labels):
            continue
        matched_labels = representation_labels & existing_labels
        if not matched_labels:
            continue
        if not (
            existing.state == "Missing"
            or existing.approval_status != "Approved"
            or tokens.issubset(existing_context)
        ):
            continue
        candidate_core = _topic_core_tokens(tokens, representation_labels)
        actual_shared_core = candidate_core & existing_core
        matched_core_count = len(actual_shared_core)
        if not actual_shared_core:
            if existing.state == "Missing" or existing.approval_status != "Approved":
                shared_core = candidate_core
            else:
                continue
        else:
            shared_core = actual_shared_core

        label_focus = len(matched_labels) / len(representation_labels | existing_labels)
        core_coverage = max(
            len(shared_core) / len(candidate_core),
            len(shared_core) / max(1, len(existing_core)),
        )
        existing_support = len(tokens & existing_context) / len(tokens)
        title_overlap = len(tokens & existing_title_tokens) / len(tokens)
        score = round(
            0.35 * label_focus
            + 0.30 * core_coverage
            + 0.20 * existing_support
            + 0.15 * title_overlap,
            4,
        )
        if score < _TOPIC_MATCH_MIN_SCORE:
            continue
        if best is None or score > best[0]:
            reason = (
                f"candidate {candidate.requirement_id} topic "
                f"{', '.join(sorted(representation_labels))} is semantically covered by "
                f"existing requirement {existing.requirement_id} "
                f"('{existing.title}')"
            )
            best = (score, matched_core_count, reason)

    if best is None:
        return None
    score, shared_core_count, reason = best
    similarity = round(min(0.95, 0.86 + 0.09 * score), 4)
    return reason, similarity, score, shared_core_count


def _topic_match_reason(
    candidate: RequirementNode, existing: RequirementNode
) -> str | None:
    details = _topic_match_details(candidate, existing)
    return details[0] if details is not None else None


def _verified_content(requirement: RequirementNode) -> str:
    return (requirement.source_quote or requirement.description or "").strip()


def _evidence_match_details(
    requirement: RequirementNode, existing: RequirementNode
) -> tuple[float, str] | None:
    """Score whether verified client wording semantically belongs to an existing requirement."""
    content = _verified_content(requirement)
    tokens = requirement_tokens(content)
    if not tokens:
        return None
    existing_context = _requirement_context_tokens(existing)
    if not existing_context:
        return None
    if normalize_requirement_text(content) == normalize_requirement_text(
        existing.source_quote
    ):
        return (
            1.0,
            f"verified evidence matches existing quote on {existing.requirement_id}",
        )

    existing_title_tokens = requirement_tokens(existing.title)
    existing_labels = _topic_labels(existing_context)
    existing_primary_labels = _topic_labels(existing_title_tokens) or existing_labels
    if not existing_primary_labels:
        shared_title = tokens & existing_title_tokens
        if shared_title:
            return (
                round(0.65 + 0.15 * min(1.0, len(shared_title) / len(tokens)), 4),
                f"verified evidence overlaps existing requirement {existing.requirement_id} title",
            )
        support = tokens & existing_context
        if support and len(support) / len(tokens) >= 0.5:
            return (
                0.65,
                f"verified evidence overlaps existing requirement {existing.requirement_id} context",
            )
        return None

    candidate_labels = _topic_labels(tokens)
    if not candidate_labels:
        allowed = existing_context | _topic_family_tokens(existing_primary_labels)
        family_intersection = tokens & _topic_family_tokens(existing_primary_labels)
        if tokens.issubset(allowed) and family_intersection:
            return (
                0.65,
                f"verified evidence terminology matches existing requirement {existing.requirement_id}",
            )
        return None

    if not candidate_labels.issubset(existing_primary_labels):
        return None
    if (
        len(existing_primary_labels) > 1
        and candidate_labels != existing_primary_labels
    ):
        return None

    existing_core = _topic_core_tokens(existing_context, existing_primary_labels)
    candidate_core = _topic_core_tokens(tokens, candidate_labels)
    shared_core = candidate_core & existing_core
    if not shared_core:
        if not (
            existing.state == "Missing"
            or existing.approval_status != "Approved"
        ):
            return None
        shared_core = candidate_core

    label_focus = len(candidate_labels & existing_primary_labels) / len(
        candidate_labels | existing_primary_labels
    )
    core_coverage = len(shared_core) / len(candidate_core)
    family_support = len(tokens & _topic_family_tokens(candidate_labels)) / len(tokens)
    exact_support = len(tokens & existing_context) / len(tokens)
    support = max(family_support, exact_support)
    score = round(
        0.45 * label_focus + 0.35 * core_coverage + 0.20 * support,
        4,
    )
    if score < _TOPIC_MATCH_MIN_SCORE:
        return None
    return (
        score,
        f"verified evidence topic {', '.join(sorted(candidate_labels))} matches "
        f"{existing.requirement_id} ('{existing.title}')",
    )


def evidence_matches_requirement(
    requirement: RequirementNode, existing: RequirementNode
) -> bool:
    return _evidence_match_details(requirement, existing) is not None


def find_evidence_association(
    requirement: RequirementNode, others: list[RequirementNode]
) -> tuple[str, float, str] | None:
    best: tuple[str, float, str] | None = None
    for other in others:
        if other is requirement or other.requirement_id == requirement.requirement_id:
            continue
        details = _evidence_match_details(requirement, other)
        if details is None:
            continue
        score, reason = details
        if best is None or score > best[1]:
            best = (other.requirement_id, score, reason)
    return best


def compare_requirements(
    requirement: RequirementNode, other: RequirementNode
) -> RequirementOverlap | None:
    title_a = normalize_requirement_text(requirement.title)
    title_b = normalize_requirement_text(other.title)
    desc_a = normalize_requirement_text(requirement.description)
    desc_b = normalize_requirement_text(other.description)
    quote_a = normalize_requirement_text(requirement.source_quote)
    quote_b = normalize_requirement_text(other.source_quote)
    same_quote = quote_a == quote_b

    if title_a and title_a == title_b and desc_a == desc_b:
        return RequirementOverlap(
            requirement_id=requirement.requirement_id,
            duplicate_of=other.requirement_id,
            kind="exact",
            similarity=1.0,
            reason="identical normalized title and description",
            same_source_quote=same_quote,
        )

    title_tokens_a = requirement_tokens(requirement.title)
    title_tokens_b = requirement_tokens(other.title)
    title_jaccard, title_containment = _token_similarity(title_tokens_a, title_tokens_b)
    if min(len(title_tokens_a), len(title_tokens_b)) >= 2 and (
        title_containment >= 0.85 or title_jaccard >= 0.75
    ):
        similarity = max(title_jaccard, title_containment)
        return RequirementOverlap(
            requirement_id=requirement.requirement_id,
            duplicate_of=other.requirement_id,
            kind="overlap",
            similarity=similarity,
            reason=f"titles share {round(similarity * 100)}% of significant tokens",
            same_source_quote=same_quote,
        )

    desc_tokens_a = requirement_tokens(requirement.description)
    desc_tokens_b = requirement_tokens(other.description)
    desc_jaccard, desc_containment = _token_similarity(desc_tokens_a, desc_tokens_b)
    desc_min = min(len(desc_tokens_a), len(desc_tokens_b))
    if desc_min >= 3 and (
        (desc_jaccard >= 0.75 and desc_containment >= 0.9)
        or (desc_jaccard >= 0.8 and desc_containment >= 0.85)
    ):
        similarity = max(desc_jaccard, desc_containment)
        return RequirementOverlap(
            requirement_id=requirement.requirement_id,
            duplicate_of=other.requirement_id,
            kind="overlap",
            similarity=similarity,
            reason=f"descriptions share {round(desc_jaccard * 100)}% of significant tokens",
            same_source_quote=same_quote,
        )

    topic_details = _topic_match_details(requirement, other)
    if topic_details is not None:
        topic_reason, topic_similarity, topic_score, matched_core = topic_details
        existing_labels = _topic_labels(_requirement_context_tokens(other))
        return RequirementOverlap(
            requirement_id=requirement.requirement_id,
            duplicate_of=other.requirement_id,
            kind="overlap",
            similarity=topic_similarity,
            reason=topic_reason,
            same_source_quote=same_quote,
            topic_score=topic_score,
            matched_core_tokens=matched_core,
            existing_topic_count=len(existing_labels),
        )

    return None


def find_overlap_for_requirement(
    requirement: RequirementNode, others: list[RequirementNode]
) -> RequirementOverlap | None:
    best: RequirementOverlap | None = None
    for other in others:
        if other is requirement or other.requirement_id == requirement.requirement_id:
            continue
        finding = compare_requirements(requirement, other)
        if finding is None:
            continue
        if best is None or _finding_rank(finding) > _finding_rank(best):
            best = finding
    return best


def find_requirement_overlaps(requirements: list[RequirementNode]) -> list[RequirementOverlap]:
    findings: list[RequirementOverlap] = []
    for index, requirement in enumerate(requirements):
        best: RequirementOverlap | None = None
        for earlier in requirements[:index]:
            finding = compare_requirements(requirement, earlier)
            if finding is None:
                continue
            if best is None or _finding_rank(finding) > _finding_rank(best):
                best = finding
            if best.kind == "exact":
                break
        if best is not None:
            findings.append(best)
    return findings


def should_suppress_overlap(finding: RequirementOverlap | None) -> bool:
    if finding is None:
        return False
    if finding.kind == "exact":
        return True
    if finding.similarity >= _DUPLICATE_SUPPRESS_SIMILARITY:
        return True
    return bool(finding.same_source_quote and finding.similarity >= 0.75)


def find_suppressing_overlap(
    requirement: RequirementNode, others: list[RequirementNode]
) -> RequirementOverlap | None:
    finding = find_overlap_for_requirement(requirement, others)
    return finding if should_suppress_overlap(finding) else None


def append_verified_quote(
    target: RequirementNode, quote: str, verified: bool = True
) -> tuple[RequirementNode, bool]:
    """Preserve the original quote and attach an additional verified quote."""
    if not verified:
        return target, False
    clean_quote = (quote or "").strip()
    if not clean_quote:
        return target, False
    known_quotes = {
        normalize_requirement_text(existing)
        for existing in [target.source_quote, *target.additional_evidence]
        if existing and existing.strip()
    }
    if normalize_requirement_text(clean_quote) in known_quotes:
        return target, False
    updated = target.model_copy(
        update={"additional_evidence": [*target.additional_evidence, clean_quote]}
    )
    return updated, True


def append_additional_evidence(
    target: RequirementNode, duplicate_candidate: RequirementNode
) -> tuple[RequirementNode, bool]:
    """Preserve the original quote and attach verified paraphrases as additional evidence."""
    return append_verified_quote(
        target, duplicate_candidate.source_quote, duplicate_candidate.quote_verified
    )


def _requirement_text(requirement: RequirementNode) -> str:
    return " ".join(
        [requirement.title, requirement.description, requirement.source_quote]
    )


def dependency_rejection_reason(
    dependent: RequirementNode, dependency: RequirementNode
) -> str | None:
    dependent_text = _requirement_text(dependent)
    dependency_text = _requirement_text(dependency)
    if not _DIRECT_PURCHASE_RE.search(dependent_text):
        return None
    if not _CART_RE.search(dependency_text):
        return None
    if _CART_RE.search(dependent_text) and not _CART_NEGATION_RE.search(dependent_text):
        return None
    return (
        f"{dependent.requirement_id} ('{dependent.title}') describes a direct-purchase/Buy Now "
        f"flow that does not require cart capability {dependency.requirement_id} "
        f"('{dependency.title}') as a prerequisite"
    )


def sanitize_new_requirement_dependencies(
    new_requirements: list[RequirementNode],
    context_requirements: list[RequirementNode],
) -> tuple[list[RequirementNode], list[str]]:
    if not new_requirements:
        return [], []
    lookup: dict[str, RequirementNode] = {}
    for req in [*context_requirements, *new_requirements]:
        lookup[req.requirement_id] = req

    cleaned_nodes: list[RequirementNode] = []
    warnings: list[str] = []
    for req in new_requirements:
        if req.approval_status == "Approved":
            cleaned_nodes.append(req)
            continue
        kept_dependencies: list[str] = []
        for dep_id in req.depends_on:
            dep_node = lookup.get(dep_id)
            reason = (
                dependency_rejection_reason(req, dep_node) if dep_node is not None else None
            )
            if reason:
                warnings.append(
                    f"[UNJUSTIFIED_DEPENDENCY_PRUNED] {reason}; dependency on {dep_id} was removed."
                )
            else:
                kept_dependencies.append(dep_id)
        if len(kept_dependencies) != len(req.depends_on):
            cleaned_nodes.append(req.model_copy(update={"depends_on": kept_dependencies}))
        else:
            cleaned_nodes.append(req)
    return cleaned_nodes, warnings
