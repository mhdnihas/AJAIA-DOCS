"""End-to-end API tests against a fresh SQLite database per test."""

import io
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import SqliteDB, TursoDB
from app.main import create_app
from app.repo import Repo

DELTA = json.dumps({"ops": [{"insert": "Hello", "attributes": {"bold": True}}, {"insert": "\n"}]})


@pytest.fixture
def make_client(tmp_path):
    repo = Repo(SqliteDB(str(tmp_path / "test.db")))
    repo.migrate_and_seed()
    app = create_app(repo)

    def _client(email: str | None = None) -> TestClient:
        c = TestClient(app)
        if email:
            assert c.post("/api/login", json={"email": email}).status_code == 200
        return c

    return _client


def test_requires_login(make_client):
    c = make_client()
    assert c.get("/api/documents").status_code == 401
    assert c.post("/api/login", json={"email": "nobody@x.dev"}).status_code == 404


def test_tampered_cookie_rejected(make_client):
    c = make_client()
    c.cookies.set("ajaia_session", "u_alice.deadbeef")
    assert c.get("/api/me").status_code == 401


def test_create_edit_reopen_preserves_formatting(make_client):
    alice = make_client("alice@ajaia.dev")
    doc = alice.post("/api/documents", json={"title": "  Plan  "}).json()["document"]
    assert doc["title"] == "Plan" and doc["version"] == 1

    r = alice.patch(f"/api/documents/{doc['id']}", json={"version": 1, "content": DELTA, "title": "Q1 Plan"})
    assert r.status_code == 200, r.text

    reopened = alice.get(f"/api/documents/{doc['id']}").json()["document"]
    assert reopened["title"] == "Q1 Plan"
    assert json.loads(reopened["content"])["ops"][0]["attributes"] == {"bold": True}
    assert reopened["version"] == 2


def test_sharing_flow_and_permissions(make_client):
    alice, bob = make_client("alice@ajaia.dev"), make_client("bob@ajaia.dev")
    doc_id = alice.post("/api/documents", json={"title": "Secret"}).json()["document"]["id"]

    # Not shared: Bob can't see it at all (404, not 403, to avoid leaking IDs).
    assert bob.get(f"/api/documents/{doc_id}").status_code == 404
    assert doc_id not in [d["id"] for d in bob.get("/api/documents").json()["shared"]]

    # Share as viewer: Bob can read but not edit, rename, share or delete.
    assert alice.post(f"/api/documents/{doc_id}/shares", json={"email": "bob@ajaia.dev", "role": "viewer"}).status_code == 200
    shared = bob.get("/api/documents").json()["shared"]
    assert {"id": doc_id, "role": "viewer"}.items() <= next(d for d in shared if d["id"] == doc_id).items()
    assert bob.get(f"/api/documents/{doc_id}").json()["document"]["role"] == "viewer"
    assert bob.patch(f"/api/documents/{doc_id}", json={"version": 1, "title": "Hacked"}).status_code == 403
    assert bob.post(f"/api/documents/{doc_id}/shares", json={"email": "carol@ajaia.dev"}).status_code == 403
    assert bob.delete(f"/api/documents/{doc_id}").status_code == 403

    # Upgrade to editor: Bob can now edit.
    alice.post(f"/api/documents/{doc_id}/shares", json={"email": "bob@ajaia.dev", "role": "editor"})
    assert bob.patch(f"/api/documents/{doc_id}", json={"version": 1, "content": DELTA}).status_code == 200

    # Owned vs shared distinction on Alice's side.
    owned = alice.get("/api/documents").json()["owned"]
    assert next(d for d in owned if d["id"] == doc_id)["share_count"] == 1

    # Revoke: Bob loses access.
    assert alice.delete(f"/api/documents/{doc_id}/shares/u_bob").status_code == 200
    assert bob.get(f"/api/documents/{doc_id}").status_code == 404


def test_share_validation(make_client):
    alice = make_client("alice@ajaia.dev")
    doc_id = alice.post("/api/documents", json={}).json()["document"]["id"]
    assert alice.post(f"/api/documents/{doc_id}/shares", json={"email": "ghost@ajaia.dev"}).status_code == 404
    assert alice.post(f"/api/documents/{doc_id}/shares", json={"email": "alice@ajaia.dev"}).status_code == 400
    assert alice.post(f"/api/documents/{doc_id}/shares", json={"email": "bob@ajaia.dev", "role": "admin"}).status_code == 422


def test_stale_version_conflict(make_client):
    alice, bob = make_client("alice@ajaia.dev"), make_client("bob@ajaia.dev")
    # Seeded welcome doc: owned by Alice, shared with Bob as editor.
    assert bob.patch("/api/documents/d_welcome", json={"version": 1, "content": DELTA}).status_code == 200
    r = alice.patch("/api/documents/d_welcome", json={"version": 1, "content": DELTA})
    assert r.status_code == 409
    assert "Bob Smith" in r.json()["error"]


def test_validation_errors(make_client):
    alice = make_client("alice@ajaia.dev")
    assert alice.post("/api/documents", json={"title": "   "}).status_code == 422
    assert alice.patch("/api/documents/d_welcome", json={"version": 1, "content": "not json"}).status_code == 422
    assert alice.patch("/api/documents/d_welcome", json={"version": 1}).status_code == 400


def test_import_markdown_and_txt(make_client):
    alice = make_client("alice@ajaia.dev")
    md = b"# Roadmap\n\nSome **bold** text <script>alert(1)</script>\n\n- one\n- two\n"
    r = alice.post("/api/documents/import", files={"file": ("roadmap.md", io.BytesIO(md), "text/markdown")})
    assert r.status_code == 201, r.text
    doc = r.json()["document"]
    assert doc["title"] == "roadmap" and doc["content_format"] == "html"
    assert "<h1>Roadmap</h1>" in doc["content"] and "<strong>bold</strong>" in doc["content"]
    assert "<li>one</li>" in doc["content"] and "<script>" not in doc["content"]

    r = alice.post("/api/documents/import", files={"file": ("notes.txt", io.BytesIO(b"a < b\nline 2"), "text/plain")})
    assert r.status_code == 201 and "<p>a &lt; b</p>" in r.json()["document"]["content"]


def test_import_docx(make_client):
    alice = make_client("alice@ajaia.dev")
    data = (Path(__file__).parent / "fixtures" / "sample.docx").read_bytes()
    r = alice.post("/api/documents/import", files={"file": ("Project Brief.docx", io.BytesIO(data))})
    assert r.status_code == 201, r.text
    content = r.json()["document"]["content"]
    assert "<h1>Project Brief</h1>" in content and "<strong>bold</strong>" in content and "<li>First point</li>" in content


def test_import_rejects_bad_files(make_client):
    alice = make_client("alice@ajaia.dev")
    up = lambda name, data: alice.post("/api/documents/import", files={"file": (name, io.BytesIO(data))})
    assert up("deck.pdf", b"%PDF-1.4").status_code == 415
    assert up("big.txt", b"x" * (2 * 1024 * 1024 + 1)).status_code == 413
    assert up("empty.md", b"").status_code == 400
    assert up("fake.docx", b"not a zip").status_code == 400


def test_seeding_is_idempotent(tmp_path):
    repo = Repo(SqliteDB(str(tmp_path / "seed.db")))
    for _ in range(3):  # e.g. several serverless cold starts
        repo.migrate_and_seed()
    assert len(repo.list_users()) == 3
    assert repo.list_documents("u_bob")["shared"][0]["id"] == "d_welcome"


def test_turso_adapter_encodes_and_decodes():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"results": [
            {"type": "ok", "response": {"type": "execute", "result": {
                "cols": [{"name": "id"}, {"name": "n"}, {"name": "x"}],
                "rows": [[{"type": "text", "value": "a"}, {"type": "integer", "value": "3"}, {"type": "null"}]],
                "affected_row_count": 0}}},
            {"type": "ok", "response": {"type": "close"}}]})

    db = TursoDB("libsql://demo.turso.io", "tok", client=httpx.Client(transport=httpx.MockTransport(handler)))
    res = db.execute("SELECT ?, ?", ("a", 3))
    assert seen["url"] == "https://demo.turso.io/v2/pipeline"
    assert seen["body"]["requests"][0]["stmt"]["args"] == [{"type": "text", "value": "a"}, {"type": "integer", "value": "3"}]
    assert res.rows == [{"id": "a", "n": 3, "x": None}]


def test_vercel_rewrite_path_is_restored(tmp_path):
    """Vercel calls the function as /api/index?__path=<rest>; the app must route to /api/<rest>."""
    from app.main import restore_rewritten_path

    repo = Repo(SqliteDB(str(tmp_path / "v.db")))
    repo.migrate_and_seed()
    c = TestClient(restore_rewritten_path(create_app(repo)))
    r = c.get("/api/index?__path=health")
    assert r.status_code == 200 and r.json()["ok"] is True
    c.post("/api/index?__path=login", json={"email": "bob@ajaia.dev"})
    assert c.get("/api/index?__path=documents/d_welcome").json()["document"]["role"] == "editor"
    assert c.get("/api/health").status_code == 200  # normal requests untouched
