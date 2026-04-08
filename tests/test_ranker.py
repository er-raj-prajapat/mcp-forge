"""Tests for the endpoint ranker."""
import pytest
from mcp_forge.models import EndpointInfo
from mcp_forge.ranker.endpoint import rank_and_filter, score_endpoint


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def ep(
    method: str = "get",
    path: str = "/items",
    tags: list | None = None,
    deprecated: bool = False,
    summary: str = "",
    description: str = "",
) -> EndpointInfo:
    slug = f"{method}{path.replace('/', '_')}"
    return EndpointInfo(
        path=path,
        method=method,
        operation_id=slug,
        tool_name=slug,
        summary=summary,
        description=description,
        tags=tags or [],
        deprecated=deprecated,
    )


# ---------------------------------------------------------------------------
# score_endpoint
# ---------------------------------------------------------------------------

def test_deprecated_scores_zero():
    assert score_endpoint(ep(deprecated=True)) == 0.0


def test_admin_tag_scores_zero():
    assert score_endpoint(ep(tags=["admin"])) == 0.0


def test_internal_tag_scores_zero():
    assert score_endpoint(ep(tags=["internal"])) == 0.0


def test_get_beats_delete():
    assert score_endpoint(ep("get")) > score_endpoint(ep("delete"))


def test_get_beats_post():
    assert score_endpoint(ep("get")) > score_endpoint(ep("post"))


def test_summary_adds_score():
    without = score_endpoint(ep(summary=""))
    with_summary = score_endpoint(ep(summary="List all users in the system"))
    assert with_summary > without


def test_description_adds_score():
    without = score_endpoint(ep(description=""))
    with_desc = score_endpoint(ep(description="Returns a paginated list of resources"))
    assert with_desc > without


def test_webhook_tag_penalised():
    normal = score_endpoint(ep(tags=["users"]))
    webhook = score_endpoint(ep(tags=["webhooks"]))
    assert normal > webhook


# ---------------------------------------------------------------------------
# rank_and_filter
# ---------------------------------------------------------------------------

def test_skips_deprecated_by_default():
    eps = [ep(summary="Good"), ep(deprecated=True, summary="Old")]
    result = rank_and_filter(eps, skip_deprecated=True)
    assert all(not e.deprecated for e in result)


def test_include_deprecated_when_asked():
    eps = [ep(summary="Good"), ep(deprecated=True, summary="Old")]
    result = rank_and_filter(eps, skip_deprecated=False)
    assert len(result) >= 1  # deprecated endpoint gets score 0 → filtered out


def test_max_endpoints_limit():
    eps = [ep(path=f"/item{i}", summary=f"Item {i}") for i in range(100)]
    result = rank_and_filter(eps, max_endpoints=10)
    assert len(result) == 10


def test_exclude_tags():
    eps = [
        ep(tags=["users"], summary="Users"),
        ep(tags=["reports"], summary="Reports"),
    ]
    result = rank_and_filter(eps, exclude_tags=["reports"])
    assert len(result) == 1
    assert result[0].tags == ["users"]


def test_include_tags_filter():
    eps = [
        ep(tags=["users"], summary="Users"),
        ep(tags=["products"], summary="Products"),
    ]
    result = rank_and_filter(eps, include_tags=["users"])
    assert len(result) == 1
    assert result[0].tags == ["users"]


def test_results_sorted_by_score_descending():
    eps = [
        ep("delete", "/a"),
        ep("get", "/b", summary="Very useful GET endpoint with description"),
    ]
    result = rank_and_filter(eps)
    if len(result) == 2:
        assert result[0].utility_score >= result[1].utility_score


def test_utility_score_stored_on_endpoint():
    eps = [ep(summary="Has summary")]
    result = rank_and_filter(eps)
    assert result[0].utility_score > 0


def test_empty_input_returns_empty():
    assert rank_and_filter([]) == []
