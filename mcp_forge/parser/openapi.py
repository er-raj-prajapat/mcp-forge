"""Parse OpenAPI 3.x and Swagger 2.0 specs into the internal APISpec model."""
from __future__ import annotations

import re
from typing import Any

from ..models import APISpec, AuthScheme, AuthType, EndpointInfo, ParameterInfo


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def load_spec(data: dict[str, Any]) -> APISpec:
    """Parse an OpenAPI 3.x or Swagger 2.0 spec dict into an APISpec."""
    if "openapi" in data:
        return _parse_openapi3(data)
    elif "swagger" in data:
        return _parse_swagger2(data)
    raise ValueError(
        "Unrecognized spec format — missing 'openapi' or 'swagger' key."
    )


# ---------------------------------------------------------------------------
# $ref resolution helpers
# ---------------------------------------------------------------------------

def _resolve_ref(ref: str, root: dict[str, Any]) -> dict[str, Any]:
    """Resolve a JSON $ref pointer such as '#/components/schemas/Pet'."""
    if not ref.startswith("#/"):
        return {}
    parts = ref[2:].split("/")
    node: Any = root
    for part in parts:
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict):
            node = node.get(part, {})
        else:
            return {}
    return node if isinstance(node, dict) else {}


def _deref(schema: Any, root: dict[str, Any], depth: int = 0) -> Any:
    """Recursively dereference $ref pointers in a schema fragment."""
    if depth > 6 or not isinstance(schema, dict):
        return schema
    if "$ref" in schema:
        return _deref(_resolve_ref(schema["$ref"], root), root, depth + 1)
    result: dict[str, Any] = {}
    for k, v in schema.items():
        if isinstance(v, dict):
            result[k] = _deref(v, root, depth + 1)
        elif isinstance(v, list):
            result[k] = [
                _deref(item, root, depth + 1) if isinstance(item, dict) else item
                for item in v
            ]
        else:
            result[k] = v
    return result


# ---------------------------------------------------------------------------
# Tool name derivation
# ---------------------------------------------------------------------------

def _make_tool_name(operation_id: str | None, method: str, path: str) -> str:
    if operation_id:
        name = re.sub(r"[^a-zA-Z0-9_]", "_", operation_id)
        name = re.sub(r"_+", "_", name).strip("_")
        return name[:64]

    parts = [method.lower()]
    for seg in path.strip("/").split("/"):
        if seg.startswith("{") and seg.endswith("}"):
            parts.append("by_" + re.sub(r"[^a-z0-9]", "_", seg[1:-1].lower()))
        elif seg:
            parts.append(re.sub(r"[^a-z0-9]", "_", seg.lower()))
    name = "_".join(p for p in parts if p)
    return (name or f"{method.lower()}_endpoint")[:64]


# ---------------------------------------------------------------------------
# OpenAPI 3.x parser
# ---------------------------------------------------------------------------

def _parse_openapi3(data: dict[str, Any]) -> APISpec:
    info = data.get("info", {})
    title = info.get("title", "API")
    version = info.get("version", "1.0.0")
    description = info.get("description", "")

    servers = data.get("servers", [])
    base_url = servers[0].get("url", "").rstrip("/") if servers else ""

    auth_schemes: list[AuthScheme] = []
    security_schemes: dict[str, Any] = (
        data.get("components", {}).get("securitySchemes", {})
    )
    for name, scheme in security_schemes.items():
        auth = _parse_security_scheme_oa3(scheme, name)
        if auth:
            auth_schemes.append(auth)

    endpoints: list[EndpointInfo] = []
    paths: dict[str, Any] = data.get("paths", {})
    for path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        if "$ref" in path_item:
            path_item = _resolve_ref(path_item["$ref"], data)

        common_params: list[dict] = path_item.get("parameters", [])

        for method in ("get", "post", "put", "patch", "delete", "head", "options"):
            op = path_item.get(method)
            if not isinstance(op, dict):
                continue

            op_id = op.get("operationId")
            tool_name = _make_tool_name(op_id, method, path)

            # Parameters
            params_raw = list(common_params) + op.get("parameters", [])
            parameters: list[ParameterInfo] = []
            seen: set[str] = set()
            for p in params_raw:
                if "$ref" in p:
                    p = _resolve_ref(p["$ref"], data)
                pname = p.get("name", "")
                if not pname or pname in seen:
                    continue
                seen.add(pname)
                schema = _deref(p.get("schema", {}), data)
                parameters.append(ParameterInfo(
                    name=pname,
                    in_=p.get("in", "query"),
                    description=p.get("description", ""),
                    required=bool(p.get("required", p.get("in") == "path")),
                    schema_=schema,
                ))

            # Request body
            request_body: dict[str, Any] | None = None
            body_content_type = "application/json"
            rb = op.get("requestBody", {})
            if rb:
                if "$ref" in rb:
                    rb = _resolve_ref(rb["$ref"], data)
                content: dict[str, Any] = rb.get("content", {})
                for ct in (
                    "application/json",
                    "application/x-www-form-urlencoded",
                    "multipart/form-data",
                ):
                    if ct in content:
                        schema = _deref(content[ct].get("schema", {}), data)
                        request_body = {
                            "schema": schema,
                            "required": rb.get("required", False),
                        }
                        body_content_type = ct
                        break

            # Response schema (first 2xx)
            response_schema: dict[str, Any] | None = None
            for status, resp_obj in op.get("responses", {}).items():
                if str(status).startswith("2"):
                    if "$ref" in resp_obj:
                        resp_obj = _resolve_ref(resp_obj["$ref"], data)
                    ct_map: dict = resp_obj.get("content", {})
                    if "application/json" in ct_map:
                        response_schema = _deref(
                            ct_map["application/json"].get("schema", {}), data
                        )
                    break

            endpoints.append(EndpointInfo(
                path=path,
                method=method,
                operation_id=op_id or tool_name,
                tool_name=tool_name,
                summary=op.get("summary", ""),
                description=op.get("description", ""),
                parameters=parameters,
                request_body=request_body,
                response_schema=response_schema,
                tags=op.get("tags", []),
                deprecated=bool(op.get("deprecated", False)),
                body_content_type=body_content_type,
            ))

    return APISpec(
        title=title,
        version=version,
        base_url=base_url,
        description=description,
        auth_schemes=auth_schemes,
        endpoints=endpoints,
        spec_format="openapi3",
        raw_spec=data,
    )


# ---------------------------------------------------------------------------
# Swagger 2.0 parser
# ---------------------------------------------------------------------------

def _parse_swagger2(data: dict[str, Any]) -> APISpec:
    info = data.get("info", {})
    title = info.get("title", "API")
    version = info.get("version", "1.0.0")
    description = info.get("description", "")

    schemes = data.get("schemes", ["https"])
    host = data.get("host", "")
    base_path = data.get("basePath", "/").rstrip("/")
    scheme = schemes[0] if schemes else "https"
    base_url = f"{scheme}://{host}{base_path}" if host else base_path

    auth_schemes: list[AuthScheme] = []
    for name, scheme_def in data.get("securityDefinitions", {}).items():
        auth = _parse_security_def_sw2(scheme_def, name)
        if auth:
            auth_schemes.append(auth)

    endpoints: list[EndpointInfo] = []
    for path, path_item in data.get("paths", {}).items():
        if not isinstance(path_item, dict):
            continue

        common_params: list[dict] = path_item.get("parameters", [])

        for method in ("get", "post", "put", "patch", "delete"):
            op = path_item.get(method)
            if not isinstance(op, dict):
                continue

            op_id = op.get("operationId")
            tool_name = _make_tool_name(op_id, method, path)

            params_raw = list(common_params) + op.get("parameters", [])
            parameters: list[ParameterInfo] = []
            seen: set[str] = set()
            request_body: dict[str, Any] | None = None
            body_content_type = "application/json"

            for p in params_raw:
                pname = p.get("name", "")
                pin = p.get("in", "query")

                if pin == "body":
                    schema = _deref(p.get("schema", {}), data)
                    request_body = {"schema": schema, "required": p.get("required", False)}
                    continue

                if pin == "formData":
                    body_content_type = "application/x-www-form-urlencoded"
                    if pname and pname not in seen:
                        seen.add(pname)
                        parameters.append(ParameterInfo(
                            name=pname,
                            in_="query",
                            description=p.get("description", ""),
                            required=bool(p.get("required", False)),
                            schema_={"type": p.get("type", "string")},
                        ))
                    continue

                if not pname or pname in seen:
                    continue
                seen.add(pname)

                schema: dict[str, Any] = {"type": p.get("type", "string")}
                for key in ("enum", "format", "description", "default"):
                    if key in p:
                        schema[key] = p[key]

                parameters.append(ParameterInfo(
                    name=pname,
                    in_=pin,
                    description=p.get("description", ""),
                    required=bool(p.get("required", pin == "path")),
                    schema_=schema,
                ))

            endpoints.append(EndpointInfo(
                path=path,
                method=method,
                operation_id=op_id or tool_name,
                tool_name=tool_name,
                summary=op.get("summary", ""),
                description=op.get("description", ""),
                parameters=parameters,
                request_body=request_body,
                tags=op.get("tags", []),
                deprecated=bool(op.get("deprecated", False)),
                body_content_type=body_content_type,
            ))

    return APISpec(
        title=title,
        version=version,
        base_url=base_url,
        description=description,
        auth_schemes=auth_schemes,
        endpoints=endpoints,
        spec_format="swagger2",
        raw_spec=data,
    )


# ---------------------------------------------------------------------------
# Security scheme parsers
# ---------------------------------------------------------------------------

def _parse_security_scheme_oa3(scheme: dict[str, Any], name: str) -> AuthScheme | None:
    stype = scheme.get("type", "").lower()

    if stype == "apikey":
        return AuthScheme(
            type=AuthType.API_KEY,
            in_=scheme.get("in", "header"),
            key_name=scheme.get("name", "X-Api-Key"),
            header_name=scheme.get("name", "X-Api-Key") if scheme.get("in") == "header" else "X-Api-Key",
        )
    if stype == "http":
        http_scheme = scheme.get("scheme", "").lower()
        if http_scheme == "bearer":
            return AuthScheme(type=AuthType.BEARER)
        if http_scheme == "basic":
            return AuthScheme(type=AuthType.BASIC)
    if stype == "oauth2":
        flows: dict = scheme.get("flows", {})
        cc = flows.get("clientCredentials", {})
        if cc:
            return AuthScheme(
                type=AuthType.OAUTH2_CLIENT,
                token_url=cc.get("tokenUrl", ""),
            )
        return AuthScheme(type=AuthType.BEARER)
    return None


def _parse_security_def_sw2(scheme: dict[str, Any], name: str) -> AuthScheme | None:
    stype = scheme.get("type", "").lower()

    if stype == "apikey":
        return AuthScheme(
            type=AuthType.API_KEY,
            in_=scheme.get("in", "header"),
            key_name=scheme.get("name", "X-Api-Key"),
            header_name=scheme.get("name", "X-Api-Key") if scheme.get("in") == "header" else "X-Api-Key",
        )
    if stype == "basic":
        return AuthScheme(type=AuthType.BASIC)
    if stype == "oauth2":
        if scheme.get("flow") == "application":
            return AuthScheme(
                type=AuthType.OAUTH2_CLIENT,
                token_url=scheme.get("tokenUrl", ""),
            )
        return AuthScheme(type=AuthType.BEARER)
    return None
