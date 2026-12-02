# Plan & Roadmap — Ajaia Docs (lightweight collaborative editor)

Timebox: **4 hours** (240 min). Rule: ship a working, deployed core first; stretch only if core is done.

## 1. Product slice (what we're building)

A small Google-Docs-style app where a user can:

1. Sign in as a seeded demo user (mocked auth)
2. Create, rename, edit (rich text), autosave and reopen documents
3. Import a `.txt`, `.md` or `.docx` file as a new editable document
4. Share a document with another user as **Viewer** or **Editor**
5. See **"My documents"** and **"Shared with me"** as separate lists

## 2. Stack decisions

| Layer | Choice | Why |
|---|---|---|
| Backend | Python 3.12 + FastAPI | Fast to build, typed validation (Pydantic), easy tests; Node not available on dev machine |
| Editor | Quill 2 (CDN, no build step) | Built-in toolbar covers bold/italic/underline/headings/lists; single bundle = low risk without a JS build |
| Frontend | Plain HTML + ES modules | No build pipeline to maintain in a 4h window |
| Storage | SQLite locally, Turso (libSQL) in prod | Same SQL dialect; zero setup locally; persistent free DB for serverless |
| Hosting | Vercel (Python function + static files) | Free, no card, instant preview URL |
| Auth | Seeded users + HMAC-signed cookie | Demonstrates ownership/sharing without building real auth |
| Tests | pytest + FastAPI TestClient | End-to-end API tests on a temp SQLite DB |

Content is stored as a **Quill Delta (JSON)** → formatting & structure preserved exactly.
Imported files are converted server-side to HTML and turned into a Delta by the editor on first open.

## 3. Scope cuts (deliberate)

- **No real-time co-editing** (CRDT/OT). Instead: optimistic concurrency (`version` check → HTTP 409 + "reload" banner) so concurrent edits never silently overwrite.
- **No real auth** (passwords/OAuth). Mocked login with seeded accounts, clearly labelled.
- **Import only** (.txt/.md/.docx, ≤ 2 MB) — no attachments storage (would need blob storage on serverless).
- No comments, version history, offline mode, images.

## 4. Roadmap & task split

| # | Phase | Tasks | Budget | Done when |
|---|---|---|---|---|
| 0 | Setup | git repo, plan, venv, deps, project skeleton | 15 min | First commit |
| 1 | Data layer | DB adapter (SQLite/Turso), schema, seed users + welcome doc | 25 min | Tables created on startup |
| 2 | Auth & access | signed-cookie login, `role_for(user, doc)` → owner/editor/viewer/none | 20 min | 401/403/404 rules enforced |
| 3 | Documents API | list (owned/shared), create, get, patch (title/content + version), delete | 25 min | CRUD works via API |
| 4 | Sharing API | list/add/update/remove shares, validation (self, unknown email, role) | 20 min | Bob sees doc Alice shared |
| 5 | Import API | .txt/.md/.docx → HTML, size/type validation | 15 min | Upload creates doc |
| 6 | Frontend | login, dashboard (2 lists, new, import, delete), editor (toolbar, rename, autosave status, share dialog, read-only for viewers) | 60 min | Full flow in browser |
| 7 | Tests | access control, conflict, import, validation | 20 min | `pytest` green |
| 8 | Deploy | vercel.json, Turso setup, smoke test live URL | 20 min | Live URL works |
| 9 | Docs | README, ARCHITECTURE, AI_WORKFLOW, SUBMISSION, video URL file | 20 min | Deliverables complete |
| — | Buffer | bugs, polish, video recording (by candidate) | ~20 min | |

**Stretch (only if ahead):** Export to Markdown/HTML · role-based permissions (already planned: viewer vs editor) · "last edited by" indicator.

## 5. Checkpoints

- **T+60 min:** backend API complete + tests started
- **T+120 min:** full flow working locally in the browser → commit
- **T+165 min:** deployed to Vercel + Turso
- **T+200 min:** docs written; remaining time = video + buffer

## 6. Risks

| Risk | Mitigation |
|---|---|
| Vercel Python cold starts / read-only FS | Turso for persistence; `/tmp` SQLite fallback documented as ephemeral |
| CDN editor load failure | Pin exact Quill version from jsDelivr |
| Lost edits from concurrent editors | Version check → 409 conflict banner |
| Running out of time | Core flow first; docs written incrementally; partial-status section in README |
