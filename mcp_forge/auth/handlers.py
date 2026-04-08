from __future__ import annotations

from ..models import APISpec, AuthScheme, AuthType


def detect_auth_scheme(spec: APISpec) -> AuthScheme:
    """Select the most appropriate auth scheme from parsed spec auth_schemes."""
    if not spec.auth_schemes:
        return AuthScheme(type=AuthType.NONE)

    priority = {
        AuthType.OAUTH2_CLIENT: 4,
        AuthType.BEARER: 3,
        AuthType.API_KEY: 2,
        AuthType.BASIC: 1,
        AuthType.NONE: 0,
    }
    best = max(spec.auth_schemes, key=lambda s: priority.get(s.type, 0))
    slug = _slugify(spec.title)

    if best.type == AuthType.API_KEY and not best.env_var:
        best.env_var = f"{slug}_API_KEY"
    elif best.type == AuthType.BEARER and not best.env_var:
        best.env_var = f"{slug}_API_KEY"
    elif best.type == AuthType.OAUTH2_CLIENT:
        if not best.client_id_env_var:
            best.client_id_env_var = f"{slug}_CLIENT_ID"
        if not best.client_secret_env_var:
            best.client_secret_env_var = f"{slug}_CLIENT_SECRET"
    elif best.type == AuthType.BASIC:
        if not best.username_env_var:
            best.username_env_var = f"{slug}_USERNAME"
        if not best.password_env_var:
            best.password_env_var = f"{slug}_PASSWORD"

    return best


def _slugify(name: str) -> str:
    import re
    return re.sub(r"[^A-Z0-9]", "_", name.upper()).strip("_")
