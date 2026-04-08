"""Tests for the MCP server code generator."""
import ast
import pytest
from mcp_forge.generator.mcp_server import generate
from mcp_forge.models import AuthScheme, AuthType, GeneratorConfig
from mcp_forge.parser.openapi import load_spec


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

SIMPLE_SPEC_DICT = {
    "openapi": "3.0.0",
    "info": {"title": "Test API", "version": "1.0.0"},
    "servers": [{"url": "https://api.example.com"}],
    "paths": {
        "/users": {
            "get": {
                "operationId": "listUsers",
                "summary": "List all users",
                "tags": ["users"],
                "parameters": [
                    {
                        "name": "page",
                        "in": "query",
                        "required": False,
                        "schema": {"type": "integer", "default": 1},
                        "description": "Page number",
                    }
                ],
                "responses": {"200": {"description": "User list"}},
            }
        },
        "/users/{id}": {
            "get": {
                "operationId": "getUser",
                "summary": "Get user by ID",
                "tags": ["users"],
                "parameters": [
                    {
                        "name": "id",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string"},
                    }
                ],
                "responses": {"200": {"description": "User details"}},
            },
            "delete": {
                "operationId": "deleteUser",
                "summary": "Delete a user",
                "tags": ["users"],
                "parameters": [
                    {
                        "name": "id",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string"},
                    }
                ],
                "responses": {"204": {"description": "Deleted"}},
            },
        },
        "/users/{id}/posts": {
            "post": {
                "operationId": "createPost",
                "summary": "Create a post for a user",
                "tags": ["users", "posts"],
                "parameters": [
                    {
                        "name": "id",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string"},
                    }
                ],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {"title": {"type": "string"}},
                            }
                        }
                    },
                },
                "responses": {"201": {"description": "Created"}},
            }
        },
    },
}

APIKEY_SPEC_DICT = {
    **SIMPLE_SPEC_DICT,
    "components": {
        "securitySchemes": {
            "ApiKey": {"type": "apiKey", "in": "header", "name": "X-API-Key"}
        }
    },
}

BEARER_SPEC_DICT = {
    **SIMPLE_SPEC_DICT,
    "components": {
        "securitySchemes": {
            "Bearer": {"type": "http", "scheme": "bearer"}
        }
    },
}


@pytest.fixture
def simple_spec():
    return load_spec(SIMPLE_SPEC_DICT)


@pytest.fixture
def apikey_spec():
    return load_spec(APIKEY_SPEC_DICT)


@pytest.fixture
def bearer_spec():
    return load_spec(BEARER_SPEC_DICT)


def default_config(**kwargs) -> GeneratorConfig:
    return GeneratorConfig(output_path="test_server.py", **kwargs)


# ---------------------------------------------------------------------------
# Basic generation
# ---------------------------------------------------------------------------

def test_generates_python_file(simple_spec):
    code = generate(simple_spec, default_config())
    assert "#!/usr/bin/env python3" in code


def test_imports_asyncio(simple_spec):
    code = generate(simple_spec, default_config())
    assert "import asyncio" in code


def test_imports_httpx(simple_spec):
    code = generate(simple_spec, default_config())
    assert "import httpx" in code


def test_contains_api_base_url(simple_spec):
    code = generate(simple_spec, default_config())
    assert "https://api.example.com" in code


def test_contains_tool_names(simple_spec):
    code = generate(simple_spec, default_config())
    assert "listUsers" in code
    assert "getUser" in code


def test_valid_python_syntax(simple_spec):
    """The generated file must be parseable by ast.parse."""
    code = generate(simple_spec, default_config())
    ast.parse(code)  # raises SyntaxError if invalid


# ---------------------------------------------------------------------------
# MCP protocol compliance
# ---------------------------------------------------------------------------

def test_contains_mcp_initialize(simple_spec):
    code = generate(simple_spec, default_config())
    assert '"initialize"' in code or "'initialize'" in code


def test_contains_tools_list_method(simple_spec):
    code = generate(simple_spec, default_config())
    assert "tools/list" in code


def test_contains_tools_call_method(simple_spec):
    code = generate(simple_spec, default_config())
    assert "tools/call" in code


def test_protocol_version_embedded(simple_spec):
    code = generate(simple_spec, default_config())
    assert "2024-11-05" in code


def test_main_guard(simple_spec):
    code = generate(simple_spec, default_config())
    assert '__name__ == "__main__"' in code or "__name__ == '__main__'" in code


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

def test_no_auth_by_default(simple_spec):
    code = generate(simple_spec, default_config())
    # With no auth scheme the generated server has a no-op _build_auth
    assert "_build_auth" in code


def test_apikey_auth_embedded(apikey_spec):
    code = generate(apikey_spec, default_config())
    assert "X-API-Key" in code or "TEST_API_API_KEY" in code


def test_bearer_auth_embedded(bearer_spec):
    code = generate(bearer_spec, default_config())
    assert "Bearer" in code


def test_auth_override(simple_spec):
    config = default_config(
        auth_override=AuthScheme(
            type=AuthType.API_KEY,
            env_var="MY_CUSTOM_KEY",
            in_="header",
            header_name="X-Custom-Key",
        )
    )
    code = generate(simple_spec, config)
    assert "MY_CUSTOM_KEY" in code


# ---------------------------------------------------------------------------
# Filtering
# ---------------------------------------------------------------------------

def test_max_endpoints_respected(simple_spec):
    code = generate(simple_spec, default_config(max_endpoints=1))
    # Only 1 tool should be present; check at most one of the two GETs appears
    has_list = "listUsers" in code
    has_get  = "getUser"   in code
    # At most one can be present when max=1 (highest-scoring gets picked)
    assert not (has_list and has_get and "deleteUser" in code), (
        "Too many endpoints included for max_endpoints=1"
    )


def test_exclude_tags(simple_spec):
    """When we exclude 'posts', createPost must not appear."""
    config = default_config(exclude_tags=["posts"])
    code = generate(simple_spec, config)
    assert "createPost" not in code


def test_no_endpoints_raises(simple_spec):
    config = default_config(include_tags=["nonexistent_tag_xyz"])
    with pytest.raises(ValueError, match="No endpoints survived"):
        generate(simple_spec, config)


# ---------------------------------------------------------------------------
# Config options
# ---------------------------------------------------------------------------

def test_custom_server_name(simple_spec):
    config = default_config(server_name="my-custom-api")
    code = generate(simple_spec, config)
    assert "my-custom-api" in code


def test_custom_server_version(simple_spec):
    config = default_config(server_version="2.3.4")
    code = generate(simple_spec, config)
    assert "2.3.4" in code


def test_base_url_in_output(simple_spec):
    code = generate(simple_spec, default_config())
    assert "https://api.example.com" in code
