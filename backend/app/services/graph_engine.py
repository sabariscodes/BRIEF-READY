from __future__ import annotations

from collections import deque
import re
from app.models.schemas import (
    ReadingOption,
    RequirementNode,
    ScopeStrip,
    ValidationIssue,
)
from app.services.requirement_integrity import (
    dependency_rejection_reason,
    find_requirement_overlaps,
)

# Deterministic architectural capability rules used to compute graph-based scope counts.
# Gemini NEVER supplies screen or database table numbers; Python derives them from
# requirement graph topology + parsed functional capabilities.
_HIGH_SCOPE_TERMS: tuple[tuple[tuple[str, ...], int, int], ...] = (
    (("auth", "login", "register", "registration", "signup", "profile", "account"), 2, 2),
    (("admin", "dashboard", "inventory", "refund", "moderation", "analytics"), 2, 1),
    (("order tracking", "order history", "tracking", "history", "status"), 2, 1),
    (("saved address", "address", "addresses", "wishlist", "notifications"), 1, 1),
    (("payment", "gateway", "stripe", "checkout", "billing", "invoice"), 1, 0),
    (("catalog", "catalogue", "product", "search", "filter"), 2, 1),
    (("cart",), 1, 0),
    (("role", "permission", "rbac", "multi-tenant"), 1, 1),
    # Multi-domain scope terms (Healthcare, Fintech, EdTech, Infra, Design System)
    (("appointment", "booking", "prescription", "clinic", "patient", "doctor", "ehr"), 2, 1),
    (("sms", "reminder", "webhook", "email queue"), 1, 1),
    (("receipt", "expense", "approval workflow", "budget", "reimbursement", "csv", "export"), 2, 1),
    (("video", "course", "quiz", "certificate", "lesson", "lms"), 2, 1),
    (("cdn", "load balanc", "auto-scal", "autoscal", "multi-region", "replication", "clustering"), 1, 1),
    (("caching", "redis", "queue", "worker", "monitoring", "observability", "audit log", "audit trail", "telemetry"), 1, 1),
    (("design system", "component library", "storybook", "multi-language", "i18n", "localization", "theming"), 2, 0),
)


def _positive_capability_corpus(parts: list[str]) -> str:
    """Keep only affirmative capability clauses so negated exclusions don't inflate scope."""
    kept: list[str] = []
    for raw_part in parts:
        if not raw_part:
            continue
        for sentence in re.split(r"[.;\n]+", raw_part):
            trimmed = re.split(
                r"\b(?:without|instead of|rather than|excludes?|excluding|except|does not include|do not include|not included|out of scope|deferred|avoids?)\b",
                sentence,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0]
            if not trimmed.strip():
                continue
            # Drop negated clauses inside a sentence (e.g. "no login or registration")
            # while keeping affirmative words before "with no ..."
            trimmed = re.split(
                r"\bwith\s+no\b|\bno\s+(?:\w+\s+)?(?:accounts?|login|registration|signup|order|saved|admin|auth|dashboards?|profiles?|analytics?|tracking|history|export|caching|cdn|scaling|tables?)\b|\bzero\s+\w+",
                trimmed,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0]
            if not trimmed.strip():
                continue
            kept.append(trimmed.strip())
    return " ".join(kept).casefold()


def validate_dependency_graph(requirements: list[RequirementNode]) -> list[ValidationIssue]:
    """Check unknown dependency IDs, duplicate IDs, and circular dependencies."""
    issues: list[ValidationIssue] = []
    seen_ids: set[str] = set()
    id_set = {r.requirement_id for r in requirements}
    req_by_id = {r.requirement_id: r for r in requirements}

    for req in requirements:
        if req.requirement_id in seen_ids:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="DUPLICATE_REQUIREMENT_ID",
                    requirement_id=req.requirement_id,
                    message=f"Duplicate requirement_id '{req.requirement_id}' detected.",
                )
            )
        seen_ids.add(req.requirement_id)

        for dep in req.depends_on:
            if dep == req.requirement_id:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="CIRCULAR_DEPENDENCY",
                        requirement_id=req.requirement_id,
                        message=f"Self-dependency detected on {req.requirement_id}.",
                    )
                )
            elif dep not in id_set:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        code="UNKNOWN_DEPENDENCY_REF",
                        requirement_id=req.requirement_id,
                        message=f"{req.requirement_id} references unknown dependency '{dep}'.",
                    )
                )
            else:
                dep_node = req_by_id.get(dep)
                reason = (
                    dependency_rejection_reason(req, dep_node)
                    if dep_node is not None
                    else None
                )
                if reason:
                    issues.append(
                        ValidationIssue(
                            severity="warning",
                            code="UNJUSTIFIED_DEPENDENCY",
                            requirement_id=req.requirement_id,
                            message=f"Unjustified dependency: {reason}.",
                        )
                    )

    # Detect duplicate titles (case-insensitive)
    title_map: dict[str, str] = {}
    for req in requirements:
        norm_title = " ".join(req.title.lower().split())
        if norm_title in title_map:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="DUPLICATE_REQUIREMENT_TITLE",
                    requirement_id=req.requirement_id,
                    message=(
                        f"{req.requirement_id} has duplicate title '{req.title}' "
                        f"(matches {title_map[norm_title]})."
                    ),
                )
            )
        else:
            title_map[norm_title] = req.requirement_id

    # Warn about exact duplicates and semantic overlaps without auto-merging them.
    for overlap in find_requirement_overlaps(requirements):
        if overlap.kind == "exact":
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="DUPLICATE_REQUIREMENT",
                    requirement_id=overlap.requirement_id,
                    message=(
                        f"{overlap.requirement_id} is an exact duplicate of "
                        f"{overlap.duplicate_of} ({overlap.reason})."
                    ),
                )
            )
        else:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="OVERLAPPING_REQUIREMENT",
                    requirement_id=overlap.requirement_id,
                    message=(
                        f"{overlap.requirement_id} semantically overlaps "
                        f"{overlap.duplicate_of} (similarity {overlap.similarity:.2f}: "
                        f"{overlap.reason}). Keep separate unless a human consolidation "
                        "decision is explicitly recorded."
                    ),
                )
            )

    # Cycle detection via 3-color DFS on valid edges
    adj: dict[str, list[str]] = {
        r.requirement_id: [d for d in r.depends_on if d in id_set]
        for r in requirements
    }
    color: dict[str, int] = {rid: 0 for rid in id_set}  # 0=unvisited, 1=visiting, 2=done

    def dfs(node: str, stack: list[str]) -> None:
        color[node] = 1
        stack.append(node)
        for nxt in adj.get(node, []):
            if color[nxt] == 1:
                cycle_slice = stack[stack.index(nxt) :] + [nxt]
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="CIRCULAR_DEPENDENCY",
                        requirement_id=node,
                        message=f"Circular dependency detected: {' -> '.join(cycle_slice)}",
                    )
                )
            elif color[nxt] == 0:
                dfs(nxt, stack)
        stack.pop()
        color[node] = 2

    for rid in sorted(id_set):
        if color[rid] == 0:
            dfs(rid, [])

    return issues


def get_downstream_dependents(
    target_id: str,
    requirements: list[RequirementNode],
) -> list[str]:
    """Return sorted list of requirement IDs that transitively depend on target_id."""
    reverse_adj: dict[str, list[str]] = {}
    for req in requirements:
        for dep in req.depends_on:
            reverse_adj.setdefault(dep, []).append(req.requirement_id)

    visited: set[str] = set()
    queue: deque[str] = deque(reverse_adj.get(target_id, []))
    while queue:
        cur = queue.popleft()
        if cur == target_id or cur in visited:
            continue
        visited.add(cur)
        for nxt in reverse_adj.get(cur, []):
            if nxt not in visited and nxt != target_id:
                queue.append(nxt)
    return sorted(visited)


def _deterministic_reading_footprint(
    req: RequirementNode,
    reading: ReadingOption,
    known_ids: set[str],
    downstream_count: int,
) -> tuple[int, int, int]:
    """Compute (screens, db_tables, dependency_edges) deterministically from graph + features."""
    corpus = _positive_capability_corpus(
        [
            reading.interpretation_title,
            reading.summary,
            *reading.implied_functionality,
            *reading.scope_inclusions,
        ]
    )

    screens = max(1, req.implied_screens)
    tables = req.implied_tables
    matched_any_heavy = False

    for keywords, scr_add, tbl_add in _HIGH_SCOPE_TERMS:
        if any(re.search(rf"\b{re.escape(kw)}\b", corpus) for kw in keywords):
            screens += scr_add
            tables += tbl_add
            if tbl_add > 0:
                matched_any_heavy = True

    if matched_any_heavy:
        extra_features = max(0, len(reading.implied_functionality) - 3)
        screens += extra_features // 2

    # Dependency edges from requirement graph + linked reading dependencies
    valid_dep_refs = {d for d in reading.dependencies if d in known_ids}
    dep_edges = len(set(req.depends_on) | valid_dep_refs) + downstream_count + max(
        0, len(reading.dependencies) - len(valid_dep_refs)
    )
    return screens, tables, dep_edges


def compute_priority_metrics(
    target_id: str,
    reading_a: ReadingOption,
    reading_b: ReadingOption,
    requirements: list[RequirementNode],
) -> tuple[ReadingOption, ReadingOption, ScopeStrip]:
    """Deterministically compute ScopeStrip and P = 0.6B + 0.4D from the requirement graph."""
    req = next((r for r in requirements if r.requirement_id == target_id), None)
    if req is None:
        raise KeyError(f"Requirement {target_id} not found in context")

    known_ids = {r.requirement_id for r in requirements}
    downstream = get_downstream_dependents(target_id, requirements)

    a_scr, a_tbl, a_dep = _deterministic_reading_footprint(
        req, reading_a, known_ids, len(downstream)
    )
    b_scr, b_tbl, b_dep = _deterministic_reading_footprint(
        req, reading_b, known_ids, len(downstream)
    )

    updated_a = reading_a.model_copy(
        update={
            "added_screens_delta": a_scr,
            "added_tables_delta": a_tbl,
            "dependency_edges_delta": a_dep,
        }
    )
    updated_b = reading_b.model_copy(
        update={
            "added_screens_delta": b_scr,
            "added_tables_delta": b_tbl,
            "dependency_edges_delta": b_dep,
        }
    )

    # B (Blocking Impact): normalized count of downstream requirements blocked by this ambiguity
    denom = max(1, len(requirements) - 1)
    blocking_b = round(min(1.0, len(downstream) / denom), 4)

    # D (Scope Divergence): normalized divergence in requirements/features, screens, tables & edges
    a_feats = {f.strip().casefold() for f in reading_a.implied_functionality + reading_a.scope_inclusions if f.strip()}
    b_feats = {f.strip().casefold() for f in reading_b.implied_functionality + reading_b.scope_inclusions if f.strip()}
    union_feats = len(a_feats | b_feats)
    sym_diff_feats = len(a_feats ^ b_feats)
    feat_div = sym_diff_feats / max(1, union_feats)

    scr_div = abs(a_scr - b_scr) / max(1, max(a_scr, b_scr))
    tbl_div = abs(a_tbl - b_tbl) / max(1, max(a_tbl, b_tbl))
    dep_div = abs(a_dep - b_dep) / max(1, max(a_dep, b_dep))

    divergence_d = round(min(1.0, (0.35 * feat_div + 0.30 * scr_div + 0.20 * tbl_div + 0.15 * dep_div)), 4)
    priority_p = round(min(1.0, max(0.0, 0.6 * blocking_b + 0.4 * divergence_d)), 4)

    strip = ScopeStrip(
        reading_a_screens=a_scr,
        reading_a_tables=a_tbl,
        reading_a_dependencies=a_dep,
        reading_b_screens=b_scr,
        reading_b_tables=b_tbl,
        reading_b_dependencies=b_dep,
        downstream_affected_ids=downstream,
        blocking_impact_b=blocking_b,
        scope_divergence_d=divergence_d,
        priority_score_p=priority_p,
    )
    return updated_a, updated_b, strip
