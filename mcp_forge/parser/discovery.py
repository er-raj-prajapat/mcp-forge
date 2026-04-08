"""Auto-discover OpenAPI specs from a base URL by probing common paths."""
from __future__ import annotations

import json
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

CANDIDATE_PATHS = [
    "/openapi.json",
    "/openapi.yaml",
    "/openapi",
    "/swagger.json",
    "/swagger.yaml",
    "/api-docs",
    "/api-docs.json",
    "/api/openapi.json",
    "/api/openapi.yaml",
    "/api/swagger.json",
    "/api/v1/openapi.json",
    "/api/v2/openapi.json",
    "/api/v3/openapi.json",
    "/v1/openapi.json",
    "/v2/openapi.json",
    "/v3/openapi.json",
    "/docs/openapi.json",
    "/docs/swagger.json",
    "/.well-known/openapi.json",
    "/spec",
    "/spec.json",
    "/spec.yaml",
    "/swagger/v1/swagger.json",
    "/swagger/v2/swagger.json",
]


async def discover_spec_url(base_url: str) -> str | None:
    """Probe common paths on *base_url* to find an OpenAPI spec."""
    base_url = base_url.rstrip("/")

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(8.0), follow_redirects=True
    ) as client:
        for path in CANDIDATE_PATHS:
            url = base_url + path
            try:
                resp = await client.get(url)
                if resp.status_code == 200 and _looks_like_spec(
                    resp.text, resp.headers.get("content-type", "")
                ):
                    logger.info("Discovered spec at %s", url)
                    return url
            except Exception:
                continue

    return None


async def fetch_spec(url: str) -> dict[str, Any]:
    """Fetch and parse an OpenAPI spec from *url*."""
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(30.0), follow_redirects=True
    ) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return _parse_content(
            resp.text, resp.headers.get("content-type", ""), url
        )


def load_spec_file(path: str) -> dict[str, Any]:
    """Load an OpenAPI spec from a local file (.json or .yaml)."""
    with open(path, "r", encoding="utf-8") as fh:
        content = fh.read()
    if path.endswith((".yaml", ".yml")):
        import yaml
        return yaml.safe_load(content)
    return json.loads(content)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _looks_like_spec(body: str, content_type: str) -> bool:
    snippet = body[:600].lower()
    return (
        '"openapi"' in snippet
        or '"swagger"' in snippet
        or "openapi:" in snippet
        or "swagger:" in snippet
    )


def _parse_content(text: str, content_type: str, url: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("{") or text.startswith("["):
        return json.loads(text)
    try:
        import yaml
        return yaml.safe_load(text)
    except Exception:
        return json.loads(text)
