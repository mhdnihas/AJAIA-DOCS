# Ajaia Docs — a lightweight collaborative document editor

A small full-stack Google-Docs-style editor: create, rename, edit (rich text), autosave and reopen documents; import `.txt` / `.md` / `.docx` files; share documents with other users as **viewer** or **editor**.

- **Live app:** https://ajaia-docs-omega-rosy.vercel.app
- **Stack:** Python 3.12 · FastAPI · Quill 2 (rich text) · SQLite (local) / Turso libSQL (production) · Vercel
- More detail: [ARCHITECTURE.md](ARCHITECTURE.md) · [AI_WORKFLOW.md](AI_WORKFLOW.md) · [PLAN.md](PLAN.md) · [SUBMISSION.md](SUBMISSION.md)

## Demo accounts (mocked auth)

There are no passwords. On the sign-in screen, pick a seeded user:

| User | Email | Seeded state |
|---|---|---|
| Alice Johnson | `alice@ajaia.dev` | Owns "Welcome to Ajaia Docs" |
| Bob Smith | `bob@ajaia.dev` | Has **editor** access to Alice's welcome doc |
| Carol Diaz | `carol@ajaia.dev` | Nothing shared yet; use her to test sharing |

**Sample files to import:** `demo-files/meeting-notes.md` and `demo-files/project-brief.docx`.

**To test sharing:** open the app in two browsers (or a normal + private window). Sign in as Alice in one and Carol in the other. As Alice, open a doc → **Share** → pick Carol → *Can view* or *Can edit*. Carol's dashboard shows it under **Shared with me**. A viewer sees a read-only document with no toolbar.

## Features

| Area | What works |
|---|---|
| Documents | Create, rename (click the title), edit, delete (owner only), reopen; autosave ~0.8 s after you stop typing, with a *Saving… / Saved* indicator |
| Rich text | Headings (H1–H3), bold, italic, underline, strikethrough, numbered and bulleted lists, quotes, links |
| File import | **.txt, .md, .docx up to 2 MB** become a new editable document (headings, bold/italic and lists are preserved). Other types are rejected with a clear message |
| Sharing | Owner shares by user with **Can view** or **Can edit**, changes roles, or revokes access. Dashboard separates **My documents** from **Shared with me** and shows role badges |
| Persistence | Documents (as Quill Delta JSON), titles and shares are stored in SQLite/libSQL and survive refresh and redeploy |
| Safety | Optimistic concurrency: if someone else saved first, you get a "reload" banner (HTTP 409) instead of silently overwriting their work |
| Validation | Empty or too-long titles, malformed content, unknown users, self-sharing, bad roles, unsupported or oversized files: all return clear errors that the UI shows |

## Run locally

Requires Python 3.11+. No database setup is needed; a SQLite file is created at `data/ajaia-docs.db`. To run against Turso instead, copy `.env.example` to `.env` and fill it in (it is loaded automatically).

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements-dev.txt
```

```bash
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000. Interactive API docs are at http://localhost:8000/api/docs.

To reset local data, stop the server and delete `data/ajaia-docs.db`. It is re-seeded on the next start.

### Tests

**Smoke test any running instance** (local or live). It covers login, create, edit, the 409 conflict, sharing, viewer permissions, import and delete:

```bash
./scripts/smoke.sh http://localhost:8000
```

**Unit/API tests:**

```bash
.venv/bin/python -m pytest -q
```

There are 13 end-to-end API tests (each uses a fresh SQLite DB). They cover login and cookie tampering; creating, editing and reopening with formatting preserved; the full sharing permission matrix (none → viewer → editor → revoked); share validation; stale-version conflict; input validation; `.md` / `.txt` / `.docx` import (including rejecting `.pdf`, oversized, empty and corrupt files); idempotent seeding (concurrent cold starts), the Vercel path rewrite, and the Turso HTTP adapter (mocked transport).

## Deploy (Vercel + Turso, free tiers)

1. **Database:** create a Turso database and token:
   ```bash
   turso db create ajaia-docs && turso db show ajaia-docs --url && turso db tokens create ajaia-docs
   ```
   Alternatively, use the Turso web dashboard.
2. **App:** import this repo in Vercel (Framework preset: *Other*). Set these environment variables:
   - `TURSO_DATABASE_URL` = `libsql://ajaia-docs-<you>.turso.io`
   - `TURSO_AUTH_TOKEN` = the token from step 1
   - `SESSION_SECRET` = any long random string
3. Deploy. Tables and seed data are created automatically on the first request. Check `GET /api/health`: it should report `"backend": "TursoDB"`.

How it's wired: Vercel serves `public/` as static files, and `vercel.json` rewrites `/api/<rest>` to the Python function as `/api/index?__path=<rest>`. A small ASGI wrapper in `app/main.py` (`restore_rewritten_path`) puts the original path back before FastAPI routes it, because Vercel invokes the function with path `/api/index`. This was found and fixed during the first deploy. Without the Turso variables, the app falls back to an **ephemeral** SQLite file in `/tmp` (fine for a smoke test, but data won't persist).

## Project layout

```
app/
  main.py        FastAPI routes, request validation, auth dependency, role checks
  repo.py        all SQL: schema, seed data, documents, shares, role_for()
  db.py          DB adapter: stdlib sqlite3 locally, Turso HTTP API in production
  auth.py        HMAC-signed session cookie (mocked login)
  importers.py   .txt / .md / .docx → HTML
api/index.py     Vercel entrypoint
public/          static frontend (no build step): index.html + dashboard.js, doc.html + editor.js
tests/           pytest suite + .docx fixture
```

## Known limitations / what's next

**Not built (deliberate cuts):**
- Real-time co-editing
- Real authentication
- File attachments
- Comments
- Version history

**Partial:**
- Concurrent edits are *detected* (409 + reload banner) but not *merged*.
- Sharing is limited to existing seeded users. There are no invite emails.

**Next with 2–4 more hours:**
1. Real-time presence and live updates (WebSocket or polling of `version`), then OT/CRDT merging (e.g. Yjs).
2. Version history: store each save as a snapshot row and add a restore UI.
3. Export to Markdown/PDF.
4. Real auth (magic link or OAuth) and invite-by-email for users who don't exist yet.
5. Playwright browser tests for the editor flows.
