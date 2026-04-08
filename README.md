# mcp-forge

> Convert any OpenAPI / Swagger spec into a standalone MCP server in under 60 seconds.

**mcp-forge** solves the cold-start problem of the agent ecosystem: every existing REST API becomes instantly agent-accessible — no manual MCP server authoring required.

```
mcp-forge generate https://petstore3.swagger.io/api/v3/openapi.json
# → mcp_server.py  (drop this single file next to your Claude Desktop config)
```

---

## Features

| | |
|---|---|
| **Spec ingestion** | OpenAPI 3.x and Swagger 2.0 — from a local file, a direct URL, or auto-discovered from a base URL |
| **Smart endpoint selection** | Ranks and scores endpoints by agent utility; skips deprecated, admin-only, and low-value routes |
| **Auth handled for you** | API key (header/query), Bearer token, OAuth2 client-credentials, HTTP Basic — injected via env vars |
| **Single-file output** | Generated server is a self-contained `.py` file with no runtime dependency on mcp-forge |
| **Serve mode** | Generates + prints the Claude Desktop JSON config snippet in one command |
| **Community registry** | SQLite-backed local registry to store and share curated API configs |

---

## Installation

```bash
pip install mcp-forge
# or from source:
git clone https://github.com/er-raj-prajapat/mcp-forge
cd mcp-forge && pip install -e .
```

**Runtime requirement for generated servers:** `pip install httpx`

---

## Quick Start

### Generate from a local spec file

```bash
mcp-forge generate ./my-api-spec.yaml -o my_api_server.py
```

### Generate from a URL

```bash
mcp-forge generate https://api.example.com/openapi.json
```

### Auto-discover the spec from a base URL

```bash
mcp-forge generate https://api.example.com
```

### Serve mode — generate + print Claude Desktop config

```bash
mcp-forge serve https://api.example.com/openapi.json
```

Output:

```json
{
  "mcpServers": {
    "example-api": {
      "command": "python",
      "args": ["/absolute/path/to/mcp_server.py"]
    }
  }
}
```

---

## CLI Reference

```
mcp-forge generate SOURCE [OPTIONS]

  SOURCE   Local file path, direct spec URL, or API base URL (auto-discovery)

Options:
  -o, --output PATH          Output file  [default: mcp_server.py]
  -n, --max-endpoints INT    Max endpoints to include  [default: 50]
  --include-tags TEXT        Comma-separated tags to include
  --exclude-tags TEXT        Comma-separated tags to exclude
  --skip-deprecated / --include-deprecated  [default: skip]
  --auth TEXT                Override auth type: none|apikey|bearer|oauth2_client|basic
  --auth-env-var TEXT        Env-var name for the API key / token
  --server-name TEXT         Override MCP server name
  --server-version TEXT      Version string  [default: 0.1.0]
  --timeout FLOAT            HTTP timeout in seconds  [default: 30.0]
  --dry-run                  Print to stdout instead of writing a file
```

```
mcp-forge discover BASE_URL    # probe for a spec and show endpoint table
mcp-forge serve    SOURCE      # generate + show Claude Desktop config

mcp-forge registry list [QUERY]
mcp-forge registry push API_NAME --spec-url URL [--author --description --tags]
mcp-forge registry pull API_NAME [-o OUTPUT]
```

---

## Authentication

The generated server reads credentials from environment variables at runtime:

| Auth type | Env var(s) | Example |
|-----------|-----------|---------|
| API key   | `<API_NAME>_API_KEY` | `export STRIPE_API_KEY=sk_...` |
| Bearer    | `<API_NAME>_API_KEY` | `export GITHUB_API_KEY=ghp_...` |
| OAuth2    | `<API_NAME>_CLIENT_ID` + `<API_NAME>_CLIENT_SECRET` | — |
| Basic     | `<API_NAME>_USERNAME` + `<API_NAME>_PASSWORD` | — |

Override the env-var name with `--auth-env-var MY_VAR`.

---

## Generated Server

The output is a single `.py` file that:

- Implements MCP JSON-RPC 2.0 over stdio
- Exposes each endpoint as a typed tool with JSON-Schema `inputSchema`
- Handles path / query / header parameters and request bodies
- Attaches pagination hints (`x-next-page`, `link`, etc.) to responses
- Works offline — no dependency on mcp-forge at runtime

```python
# Add to Claude Desktop config:
{
  "mcpServers": {
    "stripe": {
      "command": "python",
      "args": ["/path/to/mcp_server.py"],
      "env": { "STRIPE_API_KEY": "sk_live_..." }
    }
  }
}
```

---

## Community Registry

Store and share curated API configs locally:

```bash
# Publish a config
mcp-forge registry push stripe \
  --spec-url https://raw.githubusercontent.com/.../stripe-openapi.yaml \
  --auth-type bearer \
  --description "Stripe payments API" \
  --author yourname

# Browse
mcp-forge registry list payments

# Pull & generate
mcp-forge registry pull stripe
```

---

## Monetization Roadmap

The CLI is open-source and drives adoption. The hosted path:

- **mcp-forge.dev** — managed MCP server registry; deploy generated servers as hosted endpoints
- **Pay-per-agent-call** pricing for hosted servers
- Community-improved configs compound in value (network effects)

---

## Development

```bash
pip install -e ".[dev]"
pytest
```

---

## License

MIT — see [LICENSE](LICENSE).
