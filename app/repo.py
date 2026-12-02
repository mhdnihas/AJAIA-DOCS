"""Data access + access-control rules. All SQL lives here."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        email TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS documents (
        id TEXT PRIMARY KEY,
        owner_id TEXT NOT NULL REFERENCES users(id),
        title TEXT NOT NULL,
        content TEXT NOT NULL DEFAULT '',
        content_format TEXT NOT NULL DEFAULT 'delta',
        version INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        updated_by TEXT REFERENCES users(id)
    )""",
    """CREATE TABLE IF NOT EXISTS document_shares (
        document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        user_id TEXT NOT NULL REFERENCES users(id),
        role TEXT NOT NULL CHECK (role IN ('viewer', 'editor')),
        created_at TEXT NOT NULL,
        PRIMARY KEY (document_id, user_id)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_documents_owner ON documents(owner_id)",
    "CREATE INDEX IF NOT EXISTS idx_shares_user ON document_shares(user_id)",
]

SEED_USERS = [
    ("u_alice", "alice@ajaia.dev", "Alice Johnson"),
    ("u_bob", "bob@ajaia.dev", "Bob Smith"),
    ("u_carol", "carol@ajaia.dev", "Carol Diaz"),
]

WELCOME_DELTA = {
    "ops": [
        {"insert": "Welcome to Ajaia Docs"},
        {"attributes": {"header": 1}, "insert": "\n"},
        {"insert": "This document is owned by Alice and shared with Bob as an "},
        {"attributes": {"bold": True}, "insert": "editor"},
        {"insert": ". Try:\n"},
        {"insert": "Formatting text with "},
        {"attributes": {"bold": True}, "insert": "bold"},
        {"insert": ", "},
        {"attributes": {"italic": True}, "insert": "italic"},
        {"insert": " and "},
        {"attributes": {"underline": True}, "insert": "underline"},
        {"attributes": {"list": "bullet"}, "insert": "\n"},
        {"insert": "Sharing it with Carol from the Share button"},
        {"attributes": {"list": "bullet"}, "insert": "\n"},
        {"insert": "Importing a .md, .txt or .docx file from the dashboard"},
        {"attributes": {"list": "bullet"}, "insert": "\n"},
    ]
}

ROLE_RANK = {"viewer": 1, "editor": 2, "owner": 3}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Repo:
    def __init__(self, db):
        self.db = db

    # ---- setup ---------------------------------------------------------
    def migrate_and_seed(self) -> None:
        for stmt in SCHEMA:
            self.db.execute(stmt)
        for uid, email, name in SEED_USERS:
            self.db.execute(
                "INSERT OR IGNORE INTO users (id, email, name) VALUES (?, ?, ?)", (uid, email, name)
            )
        # Seed one shared doc so reviewers can see sharing immediately.
        # INSERT OR IGNORE (not check-then-insert) so concurrent cold starts
        # on serverless can't race each other into a UNIQUE violation.
        ts = now()
        inserted = self.db.execute(
            "INSERT OR IGNORE INTO documents (id, owner_id, title, content, content_format, created_at, updated_at, updated_by)"
            " VALUES ('d_welcome', 'u_alice', 'Welcome to Ajaia Docs', ?, 'delta', ?, ?, 'u_alice')",
            (json.dumps(WELCOME_DELTA), ts, ts),
        ).rowcount
        if inserted:
            self.db.execute(
                "INSERT OR IGNORE INTO document_shares (document_id, user_id, role, created_at)"
                " VALUES ('d_welcome', 'u_bob', 'editor', ?)",
                (ts,),
            )

    # ---- users ---------------------------------------------------------
    def get_user(self, user_id: str) -> dict[str, Any] | None:
        rows = self.db.execute("SELECT id, email, name FROM users WHERE id = ?", (user_id,)).rows
        return rows[0] if rows else None

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        rows = self.db.execute(
            "SELECT id, email, name FROM users WHERE email = ?", (email.strip().lower(),)
        ).rows
        return rows[0] if rows else None

    def list_users(self) -> list[dict[str, Any]]:
        return self.db.execute("SELECT id, email, name FROM users ORDER BY name").rows

    # ---- access control -----------------------------------------------
    def role_for(self, user_id: str, doc_id: str) -> str | None:
        """Return 'owner' | 'editor' | 'viewer' | None for this user on this doc."""
        rows = self.db.execute(
            "SELECT d.owner_id, s.role FROM documents d"
            " LEFT JOIN document_shares s ON s.document_id = d.id AND s.user_id = ?"
            " WHERE d.id = ?",
            (user_id, doc_id),
        ).rows
        if not rows:
            return None
        if rows[0]["owner_id"] == user_id:
            return "owner"
        return rows[0]["role"]

    # ---- documents -----------------------------------------------------
    def list_documents(self, user_id: str) -> dict[str, list[dict[str, Any]]]:
        owned = self.db.execute(
            "SELECT d.id, d.title, d.updated_at, d.owner_id, u.name AS owner_name,"
            " (SELECT COUNT(*) FROM document_shares s WHERE s.document_id = d.id) AS share_count"
            " FROM documents d JOIN users u ON u.id = d.owner_id"
            " WHERE d.owner_id = ? ORDER BY d.updated_at DESC",
            (user_id,),
        ).rows
        shared = self.db.execute(
            "SELECT d.id, d.title, d.updated_at, d.owner_id, u.name AS owner_name, s.role"
            " FROM document_shares s JOIN documents d ON d.id = s.document_id"
            " JOIN users u ON u.id = d.owner_id"
            " WHERE s.user_id = ? ORDER BY d.updated_at DESC",
            (user_id,),
        ).rows
        for d in owned:
            d["role"] = "owner"
        return {"owned": owned, "shared": shared}

    def create_document(
        self, owner_id: str, title: str, content: str = "", content_format: str = "delta"
    ) -> dict[str, Any]:
        doc_id = "d_" + uuid.uuid4().hex[:16]
        ts = now()
        self.db.execute(
            "INSERT INTO documents (id, owner_id, title, content, content_format, created_at, updated_at, updated_by)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (doc_id, owner_id, title, content, content_format, ts, ts, owner_id),
        )
        return self.get_document(doc_id)  # type: ignore[return-value]

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        rows = self.db.execute(
            "SELECT d.*, o.name AS owner_name, o.email AS owner_email, e.name AS updated_by_name"
            " FROM documents d JOIN users o ON o.id = d.owner_id"
            " LEFT JOIN users e ON e.id = d.updated_by WHERE d.id = ?",
            (doc_id,),
        ).rows
        return rows[0] if rows else None

    def update_document(
        self,
        doc_id: str,
        user_id: str,
        expected_version: int,
        title: str | None = None,
        content: str | None = None,
        content_format: str | None = None,
    ) -> bool:
        """Optimistic-concurrency update. Returns False if the version is stale."""
        sets, params = ["version = version + 1", "updated_at = ?", "updated_by = ?"], [now(), user_id]
        if title is not None:
            sets.append("title = ?")
            params.append(title)
        if content is not None:
            sets.append("content = ?")
            params.append(content)
            sets.append("content_format = ?")
            params.append(content_format or "delta")
        params += [doc_id, expected_version]
        res = self.db.execute(
            f"UPDATE documents SET {', '.join(sets)} WHERE id = ? AND version = ?", params
        )
        return res.rowcount == 1

    def delete_document(self, doc_id: str) -> None:
        self.db.execute("DELETE FROM document_shares WHERE document_id = ?", (doc_id,))
        self.db.execute("DELETE FROM documents WHERE id = ?", (doc_id,))

    # ---- sharing -------------------------------------------------------
    def list_shares(self, doc_id: str) -> list[dict[str, Any]]:
        return self.db.execute(
            "SELECT s.user_id, u.email, u.name, s.role, s.created_at FROM document_shares s"
            " JOIN users u ON u.id = s.user_id WHERE s.document_id = ? ORDER BY u.name",
            (doc_id,),
        ).rows

    def upsert_share(self, doc_id: str, user_id: str, role: str) -> None:
        self.db.execute(
            "INSERT INTO document_shares (document_id, user_id, role, created_at) VALUES (?, ?, ?, ?)"
            " ON CONFLICT(document_id, user_id) DO UPDATE SET role = excluded.role",
            (doc_id, user_id, role, now()),
        )

    def remove_share(self, doc_id: str, user_id: str) -> bool:
        return self.db.execute(
            "DELETE FROM document_shares WHERE document_id = ? AND user_id = ?", (doc_id, user_id)
        ).rowcount == 1
