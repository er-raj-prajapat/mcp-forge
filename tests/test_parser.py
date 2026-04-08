"""Tests for the OpenAPI / Swagger spec parser."""
import pytest
from mcp_forge.parser.openapi import _make_tool_name, load_spec


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

PETSTORE_OA3 = {
    "openapi": "3.0.0",
    "info": {"title": "Petstore", "version": "1.0.0"},
    "servers": [{"url": "https://petstore.example.com/v1"}],
    "components": {
        "securitySchemes": {
            "ApiKeyAuth": {
                "type": "apiKey",
                "in": "header",
                "name": "X-API-Key",
            }
        }
    },
    "paths": {
        "/pets": {
            "get": {
                "operationId": "listPets",
                "summary": "List all pets",
                "tags": ["pets"],
                "parameters": [
                    {
                        "name": "limit",
                        "in": "query",
                        "required": False,
                        "schema": {"type": "integer", "default": 10},
                        "description": "Max results to return",
                    }
                ],
                "responses": {"200": {"description": "A list of pets"}},
            },
            "post": {
                "operationId": "createPet",
                "summary": "Create a pet",
                "tags": ["pets"],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string"},
                                    "tag":  {"type": "string"},
                                },
                                "required": ["name"],
                            }
                        }
                    },
                },
                "responses": {"201": {"description": "Created"}},
            },
        },
        "/pets/{petId}": {
            "get": {
                "operationId": "showPetById",
                "summary": "Info for a specific pet",
                "tags": ["pets"],
                "parameters": [
                    {
                        "name": "petId",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string"},
                    }
                ],
                "responses": {"200": {"description": "Pet details"}},
            },
            "delete": {
                "operationId": "deletePet",
                "summary": "Delete a pet",
                "deprecated": True,
                "tags": ["pets"],
                "parameters": [
                    {
                        "name": "petId",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string"},
                    }
                ],
                "responses": {"204": {"description": "Deleted"}},
            },
        },
    },
}

PETSTORE_SW2 = {
    "swagger": "2.0",
    "info": {"title": "Petstore SW2", "version": "2.0.0"},
    "host": "petstore.swagger.io",
    "basePath": "/v2",
    "schemes": ["https"],
    "securityDefinitions": {
        "api_key": {"type": "apiKey", "name": "api_key", "in": "header"}
    },
    "paths": {
        "/pet": {
            "get": {
                "operationId": "findPets",
                "summary": "Find pets",
                "tags": ["pet"],
                "parameters": [],
                "responses": {"200": {"description": "Success"}},
            }
        }
    },
}


# ---------------------------------------------------------------------------
# OpenAPI 3.x tests
# ---------------------------------------------------------------------------

def test_oa3_title_and_version():
    spec = load_spec(PETSTORE_OA3)
    assert spec.title == "Petstore"
    assert spec.version == "1.0.0"


def test_oa3_base_url():
    spec = load_spec(PETSTORE_OA3)
    assert spec.base_url == "https://petstore.example.com/v1"


def test_oa3_format_flag():
    spec = load_spec(PETSTORE_OA3)
    assert spec.spec_format == "openapi3"


def test_oa3_endpoint_count():
    spec = load_spec(PETSTORE_OA3)
    assert len(spec.endpoints) == 4  # GET /pets, POST /pets, GET /pets/{petId}, DELETE


def test_oa3_auth_scheme():
    spec = load_spec(PETSTORE_OA3)
    assert len(spec.auth_schemes) == 1
    assert spec.auth_schemes[0].type.value == "apikey"
    assert spec.auth_schemes[0].in_ == "header"


def test_oa3_query_parameter():
    spec = load_spec(PETSTORE_OA3)
    list_pets = next(e for e in spec.endpoints if e.operation_id == "listPets")
    assert len(list_pets.parameters) == 1
    param = list_pets.parameters[0]
    assert param.name == "limit"
    assert param.in_ == "query"
    assert param.required is False


def test_oa3_path_parameter_required():
    spec = load_spec(PETSTORE_OA3)
    show = next(e for e in spec.endpoints if e.operation_id == "showPetById")
    assert show.parameters[0].name == "petId"
    assert show.parameters[0].in_ == "path"
    assert show.parameters[0].required is True


def test_oa3_request_body_parsed():
    spec = load_spec(PETSTORE_OA3)
    create = next(e for e in spec.endpoints if e.operation_id == "createPet")
    assert create.request_body is not None


def test_oa3_deprecated_flag():
    spec = load_spec(PETSTORE_OA3)
    delete = next(e for e in spec.endpoints if e.operation_id == "deletePet")
    assert delete.deprecated is True


# ---------------------------------------------------------------------------
# Swagger 2.0 tests
# ---------------------------------------------------------------------------

def test_sw2_base_url():
    spec = load_spec(PETSTORE_SW2)
    assert spec.base_url == "https://petstore.swagger.io/v2"


def test_sw2_format_flag():
    spec = load_spec(PETSTORE_SW2)
    assert spec.spec_format == "swagger2"


def test_sw2_auth_scheme():
    spec = load_spec(PETSTORE_SW2)
    assert len(spec.auth_schemes) >= 1
    assert any(s.type.value == "apikey" for s in spec.auth_schemes)


def test_sw2_endpoint_parsed():
    spec = load_spec(PETSTORE_SW2)
    assert len(spec.endpoints) == 1
    assert spec.endpoints[0].operation_id == "findPets"


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------

def test_invalid_spec_raises():
    with pytest.raises(ValueError):
        load_spec({"title": "No format key here"})


# ---------------------------------------------------------------------------
# Tool name derivation
# ---------------------------------------------------------------------------

def test_tool_name_from_operation_id():
    assert _make_tool_name("listPets", "get", "/pets") == "listPets"


def test_tool_name_sanitises_special_chars():
    name = _make_tool_name("list-all-pets.v2", "get", "/pets")
    assert "-" not in name
    assert "." not in name


def test_tool_name_from_path_fallback():
    name = _make_tool_name(None, "get", "/pets/{petId}")
    assert name.startswith("get_")
    # The generator lowercases and sanitises the segment name
    assert "petid" in name.lower() or "by_" in name


def test_tool_name_max_length():
    long_id = "a" * 100
    name = _make_tool_name(long_id, "get", "/foo")
    assert len(name) <= 64
