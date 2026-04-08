"""SQLite-backed local community registry for MCP-Forge configs."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from ..models import RegistryEntry

DB_PATH = Path.home() / ".mcp-forge" / "registry.db"


# ---------------------------------------------------------------------------
# Connection + schema
# ---------------------------------------------------------------------------

def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    _ensure_schema(conn)
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS registry (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            api_name    TEXT NOT NULL UNIQUE,
            api_url     TEXT    DEFAULT '',
            spec_url    TEXT    DEFAULT '',
            description TEXT    DEFAULT '',
            auth_type   TEXT    DEFAULT 'none',
            config_json TEXT    DEFAULT '{}',
            downloads   INTEGER DEFAULT 0,
            author      TEXT    DEFAULT '',
            tags        TEXT    DEFAULT '[]',
            created_at  TEXT    NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_api_name ON registry (api_name);
    """)
    conn.commit()


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

def push(entry: RegistryEntry) -> RegistryEntry:
    """Upsert a registry entry and return it with its assigned id."""
    with _get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM registry WHERE api_name = ?", (entry.api_name,)
        ).fetchone()

        tags_json = json.dumps(entry.tags)
        now = datetime.utcnow().isoformat()

        if existing:
            conn.execute(
                """UPDATE registry
                   SET api_url=?, spec_url=?, description=?, auth_type=?,
                       config_json=?, author=?, tags=?
                   WHERE api_name=?""",
                (
                    entry.api_url, entry.spec_url, entry.description,
                    entry.auth_type, entry.config_json,
                    entry.author, tags_json, entry.api_name,
                ),
            )
            entry.id = existing["id"]
        else:
            cur = conn.execute(
                """INSERT INTO registry
                       (api_name, api_url, spec_url, description, auth_type,
                        config_json, author, tags, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    entry.api_name, entry.api_url, entry.spec_url,
                    entry.description, entry.auth_type, entry.config_json,
                    entry.author, tags_json, now,
                ),
            )
            entry.id = cur.lastrowid
            entry.created_at = now

        conn.commit()
    return entry


def pull(api_name: str) -> RegistryEntry | None:
    """Fetch an entry by name and increment its download counter."""
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM registry WHERE api_name = ?", (api_name,)
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE registry SET downloads = downloads + 1 WHERE api_name = ?",
            (api_name,),
        )
        conn.commit()
    return _row_to_entry(row)


def list_entries(query: str = "", limit: int = 20) -> list[RegistryEntry]:
    """List entries, optionally filtered by a substring query."""
    with _get_conn() as conn:
        if query:
            rows = conn.execute(
                """SELECT * FROM registry
                   WHERE api_name LIKE ? OR description LIKE ? OR tags LIKE ?
                   ORDER BY downloads DESC, created_at DESC
                   LIMIT ?""",
                (f"%{query}%", f"%{query}%", f"%{query}%", limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT * FROM registry
                   ORDER BY downloads DESC, created_at DESC
                   LIMIT ?""",
                (limit,),
            ).fetchall()
    return [_row_to_entry(r) for r in rows]


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _row_to_entry(row: sqlite3.Row) -> RegistryEntry:
    return RegistryEntry(
        id=row["id"],
        api_name=row["api_name"],
        api_url=row["api_url"],
        spec_url=row["spec_url"],
        description=row["description"],
        auth_type=row["auth_type"],
        config_json=row["config_json"],
        downloads=row["downloads"],
        author=row["author"],
        tags=json.loads(row["tags"] or "[]"),
        created_at=row["created_at"],
    )
