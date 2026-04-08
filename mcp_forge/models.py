from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class AuthType(str, Enum):
    NONE = "none"
    API_KEY = "apikey"
    BEARER = "bearer"
    OAUTH2_CLIENT = "oauth2_client"
    BASIC = "basic"


class AuthScheme(BaseModel):
    type: AuthType = AuthType.NONE
    env_var: str = ""
    header_name: str = "Authorization"
    in_: str = "header"           # header | query | cookie
    key_name: str = ""
    token_url: str = ""
    client_id_env_var: str = ""
    client_secret_env_var: str = ""
    username_env_var: str = ""
    password_env_var: str = ""


class ParameterInfo(BaseModel):
    name: str
    in_: str                       # path | query | header | cookie
    description: str = ""
    required: bool = False
    schema_: dict[str, Any] = Field(default_factory=dict)


class EndpointInfo(BaseModel):
    path: str
    method: str
    operation_id: str
    tool_name: str
    summary: str = ""
    description: str = ""
    parameters: list[ParameterInfo] = Field(default_factory=list)
    request_body: Optional[dict[str, Any]] = None
    response_schema: Optional[dict[str, Any]] = None
    tags: list[str] = Field(default_factory=list)
    deprecated: bool = False
    utility_score: float = 0.0
    produces_json: bool = True
    body_content_type: str = "application/json"


class APISpec(BaseModel):
    title: str
    version: str
    base_url: str
    description: str = ""
    auth_schemes: list[AuthScheme] = Field(default_factory=list)
    endpoints: list[EndpointInfo] = Field(default_factory=list)
    spec_format: str = "openapi3"   # openapi3 | swagger2
    raw_spec: dict[str, Any] = Field(default_factory=dict)


class GeneratorConfig(BaseModel):
    output_path: str = "mcp_server.py"
    max_endpoints: int = 50
    include_tags: list[str] = Field(default_factory=list)
    exclude_tags: list[str] = Field(default_factory=list)
    skip_deprecated: bool = True
    auth_override: Optional[AuthScheme] = None
    server_name: str = ""
    server_version: str = "0.1.0"
    timeout: float = 30.0


class RegistryEntry(BaseModel):
    id: Optional[int] = None
    api_name: str
    api_url: str = ""
    spec_url: str = ""
    description: str = ""
    auth_type: str = "none"
    config_json: str = "{}"
    downloads: int = 0
    author: str = ""
    tags: list[str] = Field(default_factory=list)
    created_at: str = Field(
        default_factory=lambda: datetime.utcnow().isoformat()
    )
