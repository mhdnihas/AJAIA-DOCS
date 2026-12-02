"""FastAPI app: JSON API under /api, static frontend from /public."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from urllib.parse import parse_qsl, urlencode
from typing import Literal

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import BaseModel, Field, field_validator

from . import auth
from .db import connect_from_env
from .importers import MAX_UPLOAD_BYTES, ImportError_, file_to_html, title_from_filename
from .repo import ROLE_RANK, Repo

MAX_CONTENT_CHARS = 1_000_000
ROOT_DIR = Path(__file__).resolve().parent.parent
PUBLIC_DIR = ROOT_DIR / "public"


def load_dotenv(path: Path = ROOT_DIR / ".env") -> None:
    """Minimal .env loader for local dev. Real env vars (e.g. on Vercel) win."""
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if value and "PASTE_" not in value:
            os.environ.setdefault(key, value.strip('"').strip("'"))


load_dotenv()


# ---- models --------------------------------------------------------
class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=200)

class DocCreate(BaseModel):
    title: str = Field(default="Untitled document", max_length=200)

    @field_validator("title")
    @classmethod
    def clean_title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title cannot be empty.")
        return v

class DocPatch(BaseModel):
    version: int = Field(ge=1)
    title: str | None = Field(default=None, max_length=200)
    content: str | None = Field(default=None, max_length=MAX_CONTENT_CHARS)

    @field_validator("title")
    @classmethod
    def clean_title(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("Title cannot be empty.")
        return v

    @field_validator("content")
    @classmethod
    def valid_delta(cls, v: str | None) -> str | None:
        if v is None:
            return v
        try:
            parsed = json.loads(v)
        except json.JSONDecodeError as exc:
            raise ValueError("Content must be a JSON Quill delta.") from exc
        if not isinstance(parsed, dict) or not isinstance(parsed.get("ops"), list):
            raise ValueError("Content must be a JSON object with an 'ops' list.")
        return v

class ShareIn(BaseModel):
    email: str = Field(min_length=3, max_length=200)
    role: Literal["viewer", "editor"] = "viewer"


def create_app(repo: Repo | None = None) -> FastAPI:
    app = FastAPI(title="Ajaia Docs", docs_url="/api/docs", openapi_url="/api/openapi.json")
    state = {"repo": repo}
    init_lock = threading.Lock()

    def get_repo() -> Repo:
        if state["repo"] is None:
            with init_lock:  # sync deps run in a threadpool: init once
                if state["repo"] is None:
                    r = Repo(connect_from_env())
                    r.migrate_and_seed()
                    state["repo"] = r
        return state["repo"]

    def current_user(request: Request, repo: Repo = Depends(get_repo)) -> dict:
        user_id = auth.verify(request.cookies.get(auth.COOKIE_NAME))
        user = repo.get_user(user_id) if user_id else None
        if not user:
            raise HTTPException(401, "Please sign in.")
        return user

    def require_role(repo: Repo, user: dict, doc_id: str, minimum: str) -> str:
        role = repo.role_for(user["id"], doc_id)
        # 404 (not 403) when there's no access at all, so doc IDs don't leak.
        if role is None:
            raise HTTPException(404, "Document not found.")
        if ROLE_RANK[role] < ROLE_RANK[minimum]:
            raise HTTPException(403, f"You need {minimum} access to do that.")
        return role

    # ---- error shape ---------------------------------------------------
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        body = {"error": exc.detail}
        if exc.status_code == 404 and exc.detail == "Not Found":
            # Unmatched route: report what path the app actually saw (deploy debugging).
            body = {"error": "No such route.", "path": request.url.path,
                    "root_path": request.scope.get("root_path", "")}
        return JSONResponse(body, status_code=exc.status_code)

    # ---- auth ----------------------------------------------------------
    @app.get("/api/health")
    def health(repo: Repo = Depends(get_repo)):
        return {"ok": True, "backend": type(repo.db).__name__}

    @app.get("/api/users")
    def users(repo: Repo = Depends(get_repo)):
        # Public on purpose: the demo login screen lists seeded accounts.
        return {"users": repo.list_users()}

    @app.post("/api/login")
    def login(body: LoginIn, response: Response, repo: Repo = Depends(get_repo)):
        user = repo.get_user_by_email(body.email)
        if not user:
            raise HTTPException(404, "No demo user with that email.")
        response.set_cookie(
            auth.COOKIE_NAME,
            auth.sign(user["id"]),
            httponly=True,
            samesite="lax",
            secure=bool(os.environ.get("VERCEL")),
            max_age=60 * 60 * 24 * 7,
        )
        return {"user": user}

    @app.post("/api/logout")
    def logout(response: Response):
        response.delete_cookie(auth.COOKIE_NAME)
        return {"ok": True}

    @app.get("/api/me")
    def me(user: dict = Depends(current_user)):
        return {"user": user}

    # ---- documents -----------------------------------------------------
    def doc_payload(repo: Repo, doc_id: str, role: str) -> dict:
        doc = repo.get_document(doc_id)
        if not doc:
            raise HTTPException(404, "Document not found.")
        doc["role"] = role
        return {"document": doc}

    @app.get("/api/documents")
    def list_docs(user: dict = Depends(current_user), repo: Repo = Depends(get_repo)):
        return repo.list_documents(user["id"])

    @app.post("/api/documents", status_code=201)
    def create_doc(
        body: DocCreate | None = None,
        user: dict = Depends(current_user),
        repo: Repo = Depends(get_repo),
    ):
        doc = repo.create_document(user["id"], (body or DocCreate()).title)
        return doc_payload(repo, doc["id"], "owner")

    @app.post("/api/documents/import", status_code=201)
    async def import_doc(
        file: UploadFile = File(...),
        user: dict = Depends(current_user),
        repo: Repo = Depends(get_repo),
    ):
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        try:
            html = file_to_html(file.filename or "", data)
        except ImportError_ as exc:
            code = 413 if "larger" in str(exc) else 415 if "Unsupported" in str(exc) else 400
            raise HTTPException(code, str(exc)) from exc
        doc = repo.create_document(
            user["id"], title_from_filename(file.filename or ""), html, content_format="html"
        )
        return doc_payload(repo, doc["id"], "owner")

    @app.get("/api/documents/{doc_id}")
    def get_doc(doc_id: str, user: dict = Depends(current_user), repo: Repo = Depends(get_repo)):
        role = require_role(repo, user, doc_id, "viewer")
        return doc_payload(repo, doc_id, role)

    @app.patch("/api/documents/{doc_id}")
    def patch_doc(
        doc_id: str,
        body: DocPatch,
        user: dict = Depends(current_user),
        repo: Repo = Depends(get_repo),
    ):
        role = require_role(repo, user, doc_id, "editor")
        if body.title is None and body.content is None:
            raise HTTPException(400, "Nothing to update.")
        ok = repo.update_document(
            doc_id, user["id"], body.version, title=body.title, content=body.content
        )
        if not ok:
            latest = repo.get_document(doc_id)
            raise HTTPException(
                409,
                f"This document was changed by {latest['updated_by_name'] or 'someone else'}"
                " since you opened it. Reload to get the latest version.",
            )
        return doc_payload(repo, doc_id, role)

    @app.delete("/api/documents/{doc_id}", status_code=204)
    def delete_doc(doc_id: str, user: dict = Depends(current_user), repo: Repo = Depends(get_repo)):
        require_role(repo, user, doc_id, "owner")
        repo.delete_document(doc_id)
        return Response(status_code=204)

    # ---- sharing -------------------------------------------------------
    @app.get("/api/documents/{doc_id}/shares")
    def list_shares(doc_id: str, user: dict = Depends(current_user), repo: Repo = Depends(get_repo)):
        require_role(repo, user, doc_id, "viewer")
        return {"shares": repo.list_shares(doc_id)}

    @app.post("/api/documents/{doc_id}/shares")
    def add_share(
        doc_id: str,
        body: ShareIn,
        user: dict = Depends(current_user),
        repo: Repo = Depends(get_repo),
    ):
        require_role(repo, user, doc_id, "owner")
        target = repo.get_user_by_email(body.email)
        if not target:
            raise HTTPException(404, f"No user with email {body.email.strip()}.")
        if target["id"] == user["id"]:
            raise HTTPException(400, "You already own this document.")
        repo.upsert_share(doc_id, target["id"], body.role)
        return {"shares": repo.list_shares(doc_id)}

    @app.delete("/api/documents/{doc_id}/shares/{user_id}")
    def remove_share(
        doc_id: str, user_id: str, user: dict = Depends(current_user), repo: Repo = Depends(get_repo)
    ):
        require_role(repo, user, doc_id, "owner")
        if not repo.remove_share(doc_id, user_id):
            raise HTTPException(404, "That user doesn't have access.")
        return {"shares": repo.list_shares(doc_id)}

    # Static frontend (on Vercel, /public is served by the CDN instead).
    if PUBLIC_DIR.is_dir():
        app.mount("/", StaticFiles(directory=PUBLIC_DIR, html=True), name="static")

    return app


def restore_rewritten_path(asgi_app):
    """Vercel rewrites /api/<rest> -> /api/index?__path=<rest> (see vercel.json) and
    invokes the function with path /api/index. Put the original path back so
    FastAPI can route it. A no-op for normal (local) requests."""

    async def wrapped(scope, receive, send):
        if scope["type"] == "http" and scope.get("path") in ("/api/index", "/api/index.py"):
            query = parse_qsl(scope.get("query_string", b"").decode(), keep_blank_values=True)
            original = next((v for k, v in query if k == "__path"), None)
            if original is not None:
                path = "/api/" + original.lstrip("/")
                rest = urlencode([(k, v) for k, v in query if k != "__path"])
                scope = {**scope, "path": path, "raw_path": path.encode(), "query_string": rest.encode()}
        await asgi_app(scope, receive, send)

    return wrapped


app = restore_rewritten_path(create_app())
