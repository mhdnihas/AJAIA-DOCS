# Architecture note

![Ajaia Docs architecture](docs/architecture.png)

_Diagram source: [docs/architecture.svg](docs/architecture.svg)_

## Shape of the system

```
Browser (static HTML + ES modules, Quill 2 editor)
   │  fetch JSON, cookie session
   ▼
FastAPI (app/main.py) ── validation (Pydantic) ── auth dependency ── role check
   │
Repo (app/repo.py)  ── all SQL + access rules in one place
   │
DB adapter (app/db.py) ── sqlite3 file (local/tests)  |  Turso libSQL over HTTPS (prod)
```

The frontend has no build step. Vercel serves `public/` from its CDN and routes `/api/*` to one Python function.

## Data model

```
users(id, email, name)
documents(id, owner_id → users, title, content, content_format, version, created_at, updated_at, updated_by)
document_shares(document_id → documents, user_id → users, role ∈ {viewer, editor})   PK(document_id, user_id)
```

- **Ownership** is a column on the document, not a share row. That makes "owned vs shared" a simple query, and the owner can never be accidentally downgraded or removed.
- **Access** is resolved by one function, `Repo.role_for(user, doc)`, which returns `owner | editor | viewer | None`. Each endpoint states the minimum role it needs (`viewer` to read, `editor` to edit or rename, `owner` to share or delete). With no access at all the API returns **404, not 403**, so document IDs don't leak.

## Key decisions and why

| Decision | Why | Tradeoff |
|---|---|---|
| **Store content as Quill Delta JSON** | Lossless round-trip of formatting and structure. The server can validate its shape (`{"ops": [...]}`). It is not executable markup | Not human-readable in the DB; export needs a converter |
| **Imports stored as HTML and converted to Delta on first open** | Server-side converters (mammoth for .docx, python-markdown for .md) output HTML; Quill's clipboard parser maps HTML onto its schema and drops anything unknown (scripts, styles) | The first open of an imported doc performs one extra save |
| **Optimistic concurrency (`version` column)** | `UPDATE … WHERE id=? AND version=?`: a stale save fails with 409 and names who changed the doc. Cheap, and prevents silent data loss when two editors work at once | Detects conflicts but doesn't merge them; real-time CRDT was out of scope |
| **Mocked auth: seeded users + HMAC-signed cookie** | Ownership and sharing are the parts being evaluated; password or OAuth flows would take an hour and add nothing to that. Signing stops users from editing the cookie to impersonate someone | No real identity; clearly labelled as demo |
| **SQLite locally, Turso in production, behind one tiny adapter** | Zero setup for reviewers running locally; a persistent free DB for serverless hosting (Vercel's filesystem is ephemeral). Same SQL dialect, so no ORM needed | The custom Turso HTTP client is about 40 lines; it is covered by a mocked-transport test |
| **Quill 2 from a CDN, no frontend build** | The toolbar covers every required format out of the box; one pinned bundle means no bundler to configure in a 4-hour window | Less flexible than Tiptap/ProseMirror for advanced features such as comments and suggestions |
| **Autosave with debounce + a single in-flight save** | Matches Google Docs expectations (no Save button); serialising saves avoids out-of-order writes racing each other | A failed save retries every 3 s; there is no offline queue |

## What I prioritised

1. **Correct access control.** This is the core of "sharing", and the easiest part to get subtly wrong, so it is centralised in one function and covered by the most tests.
2. **An editing experience that feels like a product:** autosave state, rename-in-place, read-only mode for viewers, and the conflict banner.
3. **Deployability:** the production storage choice was made on day one rather than retrofitted.

## Deprioritised

- Real-time collaboration and presence
- Comments and suggestion mode
- Version history
- Attachments (they need blob storage)
- Real auth and invite emails
- Mobile polish beyond a basic responsive layout

These are listed with next steps in the README.

## Validation and error handling

- Pydantic models enforce title length and non-emptiness, content size (1 MB) and shape, role enum, and email length.
- The import checks extension allow-list, a 2 MB limit, empty files, invalid UTF-8 and corrupt .docx. Errors map to 415, 413 and 400 respectively.
- All errors return `{ "error": "…" }`, and the UI shows that message in a toast, inline in the share dialog, or in the save-status indicator.
