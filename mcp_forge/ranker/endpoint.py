"""Score and filter API endpoints by their agent-utility value."""
from __future__ import annotations

from ..models import EndpointInfo

# Tags whose presence signals low agent value
LOW_VALUE_TAGS: frozenset[str] = frozenset({
    "admin", "internal", "debug", "deprecated", "test",
    "webhook", "webhooks", "callback", "callbacks",
    "monitoring", "health", "metrics", "infrastructure",
    "system", "management",
})

# Tags whose presence signals zero agent value (skip entirely)
SKIP_TAGS: frozenset[str] = frozenset({
    "admin", "internal",
})

METHOD_BONUS: dict[str, float] = {
    "get": 20.0,
    "post": 10.0,
    "put": 5.0,
    "patch": 5.0,
    "delete": -5.0,
    "head": -15.0,
    "options": -20.0,
}


def score_endpoint(ep: EndpointInfo) -> float:
    """Return a utility score (0–100) for *ep*. 0 means skip."""
    if ep.deprecated:
        return 0.0

    ep_tags = {t.lower() for t in ep.tags}

    if ep_tags & SKIP_TAGS:
        return 0.0

    score = 50.0

    # Tag penalty
    if ep_tags & LOW_VALUE_TAGS:
        score -= 20.0

    # Method bonus
    score += METHOD_BONUS.get(ep.method.lower(), 0.0)

    # Quality bonuses
    if ep.summary:
        score += 10.0
    if ep.description and len(ep.description) > 20:
        score += 5.0
    if ep.response_schema:
        score += 5.0

    # Penalise overloaded endpoints (too many required params)
    required_count = sum(1 for p in ep.parameters if p.required)
    if required_count > 5:
        score -= (required_count - 5) * 3.0

    # Penalise deeply nested paths (likely private/admin routes)
    depth = ep.path.count("/")
    if depth > 5:
        score -= (depth - 5) * 2.0

    return max(0.0, score)


def rank_and_filter(
    endpoints: list[EndpointInfo],
    max_endpoints: int = 50,
    include_tags: list[str] | None = None,
    exclude_tags: list[str] | None = None,
    skip_deprecated: bool = True,
) -> list[EndpointInfo]:
    """Score, filter and return the highest-value endpoints (up to *max_endpoints*)."""
    include_set = {t.lower() for t in (include_tags or [])}
    exclude_set = {t.lower() for t in (exclude_tags or [])}

    scored: list[EndpointInfo] = []
    for ep in endpoints:
        if skip_deprecated and ep.deprecated:
            continue

        ep_tags = {t.lower() for t in ep.tags}

        if exclude_set and ep_tags & exclude_set:
            continue
        if include_set and not (ep_tags & include_set):
            continue

        ep.utility_score = score_endpoint(ep)
        if ep.utility_score > 0:
            scored.append(ep)

    scored.sort(key=lambda e: e.utility_score, reverse=True)
    return scored[:max_endpoints]
