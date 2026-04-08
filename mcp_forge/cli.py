"""mcp-forge CLI — generate MCP servers from OpenAPI specs."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table

from .models import AuthScheme, AuthType, GeneratorConfig
from .parser.discovery import discover_spec_url, fetch_spec, load_spec_file
from .parser.openapi import load_spec
from .generator.mcp_server import generate
from .registry import db as registry

app = typer.Typer(
    name="mcp-forge",
    help=(
        "[bold]mcp-forge[/bold]  —  Convert any OpenAPI/Swagger spec into a "
        "standalone MCP server in under 60 seconds."
    ),
    add_completion=False,
    rich_markup_mode="rich",
)

console     = Console()
err_console = Console(stderr=True)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _resolve_spec(source: str) -> dict:
    """Load spec from a local file, a direct spec URL, or auto-discover."""
    if source.startswith(("http://", "https://")):
        data = asyncio.run(_fetch_or_discover(source))
        if data is None:
            err_console.print(
                f"[red]Could not find an OpenAPI spec at or near: {source}[/red]\n"
                "Try passing the spec URL directly, e.g. https://api.example.com/openapi.json"
            )
            raise typer.Exit(1)
        return data
    return load_spec_file(source)


async def _fetch_or_discover(url: str) -> dict | None:
    """Try *url* as a direct spec, then fall back to auto-discovery."""
    try:
        data = await fetch_spec(url)
        if "openapi" in data or "swagger" in data:
            return data
    except Exception:
        pass
    discovered = await discover_spec_url(url)
    if discovered:
        return await fetch_spec(discovered)
    return None


def _print_claude_config(abs_path: str, server_name: str) -> None:
    config_dict = {
        "mcpServers": {
            server_name: {
                "command": sys.executable,
                "args": [abs_path],
            }
        }
    }
    snippet = json.dumps(config_dict, indent=2)
    console.print(Panel(
        Syntax(snippet, "json", theme="monokai"),
        title="[bold green]Claude Desktop Config[/bold green]",
        subtitle="Add to  ~/.claude.json  or  claude_desktop_config.json",
        border_style="green",
    ))


# ---------------------------------------------------------------------------
# generate command
# ---------------------------------------------------------------------------

@app.command("generate")
def generate_cmd(
    source: str = typer.Argument(
        ...,
        help="OpenAPI spec source: local file path, spec URL, or API base URL.",
        metavar="SOURCE",
    ),
    output: Path = typer.Option(
        Path("mcp_server.py"), "--output", "-o",
        help="Output file for the generated MCP server.",
    ),
    max_endpoints: int = typer.Option(
        50, "--max-endpoints", "-n",
        help="Maximum number of endpoints to include.",
    ),
    include_tags: Optional[str] = typer.Option(
        None, "--include-tags",
        help="Comma-separated tags to include (only these).",
    ),
    exclude_tags: Optional[str] = typer.Option(
        None, "--exclude-tags",
        help="Comma-separated tags to exclude.",
    ),
    skip_deprecated: bool = typer.Option(
        True, "--skip-deprecated/--include-deprecated",
        help="Whether to skip deprecated endpoints.",
    ),
    auth: Optional[str] = typer.Option(
        None, "--auth",
        help="Override auth type: none | apikey | bearer | oauth2_client | basic",
    ),
    auth_env_var: Optional[str] = typer.Option(
        None, "--auth-env-var",
        help="Env-var name for the API key / bearer token.",
    ),
    server_name: Optional[str] = typer.Option(
        None, "--server-name",
        help="Override the MCP server name.",
    ),
    server_version: str = typer.Option(
        "0.1.0", "--server-version",
        help="Version string embedded in the generated server.",
    ),
    timeout: float = typer.Option(
        30.0, "--timeout",
        help="HTTP timeout (seconds) for the generated server's requests.",
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run",
        help="Print generated code to stdout instead of writing a file.",
    ),
):
    """[bold]Generate[/bold] a standalone MCP server from an OpenAPI spec."""
    console.print(
        f"[bold]mcp-forge generate[/bold]  "
        f"Loading spec from [cyan]{source}[/cyan] …"
    )

    try:
        raw_spec = _resolve_spec(source)
    except (FileNotFoundError, ValueError) as exc:
        err_console.print(f"[red]Error loading spec:[/red] {exc}")
        raise typer.Exit(1)

    try:
        spec = load_spec(raw_spec)
    except ValueError as exc:
        err_console.print(f"[red]Error parsing spec:[/red] {exc}")
        raise typer.Exit(1)

    console.print(
        f"[green]✓[/green]  Parsed [bold]{spec.title}[/bold] {spec.version}"
        f"  ({len(spec.endpoints)} endpoints, "
        f"{len(spec.auth_schemes)} auth scheme(s))"
    )

    auth_override: Optional[AuthScheme] = None
    if auth:
        auth_override = AuthScheme(
            type=AuthType(auth),
            env_var=auth_env_var or "",
        )

    config = GeneratorConfig(
        output_path=str(output),
        max_endpoints=max_endpoints,
        include_tags=[t.strip() for t in include_tags.split(",")] if include_tags else [],
        exclude_tags=[t.strip() for t in exclude_tags.split(",")] if exclude_tags else [],
        skip_deprecated=skip_deprecated,
        auth_override=auth_override,
        server_name=server_name or "",
        server_version=server_version,
        timeout=timeout,
    )

    try:
        code = generate(spec, config)
    except ValueError as exc:
        err_console.print(f"[red]Generation error:[/red] {exc}")
        raise typer.Exit(1)

    if dry_run:
        console.print(Syntax(code, "python", theme="monokai", line_numbers=True))
        return

    output.write_text(code, encoding="utf-8")
    console.print(f"[green]✓[/green]  Written to [bold]{output.resolve()}[/bold]")
    console.print()
    _print_claude_config(str(output.resolve()), config.server_name or spec.title.lower().replace(" ", "-"))


# ---------------------------------------------------------------------------
# serve command
# ---------------------------------------------------------------------------

@app.command("serve")
def serve_cmd(
    source: str = typer.Argument(
        ...,
        help="OpenAPI spec source: file path, spec URL, or base URL.",
        metavar="SOURCE",
    ),
    output: Path = typer.Option(
        Path("mcp_server.py"), "--output", "-o",
        help="Path to write the generated server file.",
    ),
    max_endpoints: int = typer.Option(50, "--max-endpoints", "-n"),
    server_name: Optional[str] = typer.Option(None, "--server-name"),
):
    """
    [bold]Generate[/bold] and print the ready-to-use Claude Desktop config.

    Writes the server file then shows the JSON snippet to paste into
    ~/.claude.json so you can start using it immediately.
    """
    console.print(
        f"[bold]mcp-forge serve[/bold]  "
        f"Generating server from [cyan]{source}[/cyan] …"
    )

    try:
        raw_spec = _resolve_spec(source)
        spec     = load_spec(raw_spec)
    except Exception as exc:
        err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1)

    config = GeneratorConfig(
        output_path=str(output),
        max_endpoints=max_endpoints,
        server_name=server_name or "",
    )

    try:
        code = generate(spec, config)
    except ValueError as exc:
        err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1)

    output.write_text(code, encoding="utf-8")
    abs_path = str(output.resolve())
    console.print(f"[green]✓[/green]  Server written → [bold]{abs_path}[/bold]")
    console.print()
    _print_claude_config(abs_path, config.server_name or spec.title.lower().replace(" ", "-"))


# ---------------------------------------------------------------------------
# discover command
# ---------------------------------------------------------------------------

@app.command("discover")
def discover_cmd(
    base_url: str = typer.Argument(
        ..., help="API base URL to probe for an OpenAPI spec."
    ),
):
    """[bold]Auto-discover[/bold] an OpenAPI spec at the given base URL."""
    console.print(
        f"[bold]mcp-forge discover[/bold]  Probing [cyan]{base_url}[/cyan] …"
    )

    spec_url = asyncio.run(discover_spec_url(base_url))
    if not spec_url:
        err_console.print("[red]No OpenAPI spec found at that URL.[/red]")
        raise typer.Exit(1)

    console.print(f"[green]✓[/green]  Found spec at: [cyan]{spec_url}[/cyan]")

    try:
        raw_spec = asyncio.run(fetch_spec(spec_url))
        spec     = load_spec(raw_spec)

        table = Table(
            title=f"{spec.title}  {spec.version}",
            show_header=True,
            header_style="bold magenta",
        )
        table.add_column("Method", style="cyan",  width=8)
        table.add_column("Path",   style="white")
        table.add_column("Summary", style="dim")

        for ep in spec.endpoints[:25]:
            table.add_row(
                ep.method.upper(),
                ep.path,
                (ep.summary or "")[:70],
            )
        if len(spec.endpoints) > 25:
            table.add_row("…", f"  +{len(spec.endpoints) - 25} more", "")

        console.print(table)
        console.print(
            f"\n[bold]Generate MCP server:[/bold]  "
            f"mcp-forge generate {spec_url}"
        )
    except Exception:
        console.print(f"\n[bold]Generate MCP server:[/bold]  mcp-forge generate {spec_url}")


# ---------------------------------------------------------------------------
# registry sub-commands
# ---------------------------------------------------------------------------

registry_app = typer.Typer(
    name="registry",
    help="Community registry — push and pull MCP-Forge configs.",
    rich_markup_mode="rich",
)
app.add_typer(registry_app)


@registry_app.command("list")
def registry_list(
    query: str = typer.Argument("", help="Filter by name or description."),
    limit: int = typer.Option(20, "--limit", "-n", help="Max results."),
):
    """[bold]List[/bold] entries in the local community registry."""
    entries = registry.list_entries(query=query, limit=limit)
    if not entries:
        console.print("[yellow]Registry is empty.[/yellow]  Use 'registry push' to add entries.")
        return

    table = Table(title="MCP-Forge Registry", show_header=True, header_style="bold magenta")
    table.add_column("API Name",    style="bold")
    table.add_column("Auth",        style="cyan",  width=14)
    table.add_column("Downloads",   justify="right")
    table.add_column("Author",      style="dim",   width=16)
    table.add_column("Description")

    for e in entries:
        table.add_row(
            e.api_name,
            e.auth_type,
            str(e.downloads),
            e.author or "—",
            (e.description or "")[:60],
        )
    console.print(table)


@registry_app.command("push")
def registry_push(
    api_name: str = typer.Argument(..., help="Unique API name (e.g. 'stripe', 'github')."),
    spec_url: str = typer.Option(
        ..., "--spec-url", "-s",
        help="URL of the OpenAPI spec.",
    ),
    description: str  = typer.Option("", "--description", "-d"),
    author: str       = typer.Option("", "--author", "-a"),
    auth_type: str    = typer.Option("none", "--auth-type"),
    tags: Optional[str] = typer.Option(
        None, "--tags",
        help="Comma-separated tags (e.g. 'payments,finance').",
    ),
):
    """[bold]Push[/bold] an API config to the local registry."""
    from .models import RegistryEntry

    entry = RegistryEntry(
        api_name=api_name,
        spec_url=spec_url,
        description=description,
        author=author,
        auth_type=auth_type,
        tags=[t.strip() for t in tags.split(",")] if tags else [],
    )
    saved = registry.push(entry)
    console.print(
        f"[green]✓[/green]  Saved [bold]{api_name}[/bold] to registry  (id={saved.id})"
    )


@registry_app.command("pull")
def registry_pull(
    api_name: str = typer.Argument(..., help="API name to pull."),
    output: Path = typer.Option(
        Path("mcp_server.py"), "--output", "-o",
        help="Output file for the generated server.",
    ),
    max_endpoints: int = typer.Option(50, "--max-endpoints", "-n"),
):
    """[bold]Pull[/bold] a registry entry and generate its MCP server."""
    entry = registry.pull(api_name)
    if not entry:
        err_console.print(
            f"[red]No registry entry found for:[/red] {api_name}\n"
            "Use 'mcp-forge registry list' to browse available entries."
        )
        raise typer.Exit(1)

    console.print(f"[green]✓[/green]  Found [bold]{api_name}[/bold] in registry")

    if not entry.spec_url:
        err_console.print("[red]Registry entry has no spec URL.[/red]")
        raise typer.Exit(1)

    try:
        raw_spec = asyncio.run(fetch_spec(entry.spec_url))
        spec     = load_spec(raw_spec)
    except Exception as exc:
        err_console.print(f"[red]Error loading spec:[/red] {exc}")
        raise typer.Exit(1)

    config = GeneratorConfig(
        output_path=str(output),
        max_endpoints=max_endpoints,
        server_name=api_name.lower().replace(" ", "-"),
    )

    try:
        code = generate(spec, config)
    except ValueError as exc:
        err_console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1)

    output.write_text(code, encoding="utf-8")
    console.print(f"[green]✓[/green]  Generated [bold]{output.resolve()}[/bold]")
    console.print()
    _print_claude_config(str(output.resolve()), api_name.lower().replace(" ", "-"))


if __name__ == "__main__":
    app()
