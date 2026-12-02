# Submission — Ajaia AI-Native Full Stack Developer Assignment

**Candidate:** Muhammed Nihas, AI Engineer

## Links

| | |
|---|---|
| **Live app** | https://ajaia-docs-omega-rosy.vercel.app |
| **Walkthrough video** | https://www.youtube.com/watch?v=ie9u8aOiRgU |
| **Google Drive folder** | https://drive.google.com/drive/folders/1LwqBrLxNgdOx349JgTS2SYg6-esrtI7b?usp=sharing |
| **Source (GitHub)** | https://github.com/mhdnihas/AJAIA-DOCS |

## Test accounts (no passwords)

Pick a user on the sign-in screen.

| User | Seeded state |
|---|---|
| `alice@ajaia.dev` | Owns "Welcome to Ajaia Docs" |
| `bob@ajaia.dev` | Has **editor** access to Alice's welcome doc |
| `carol@ajaia.dev` | Nothing shared yet; use her to test new shares |

## 2-minute review path

1. Sign in as **Alice**. Click **+ New document**, rename it, and format text (heading, bold, italic, underline, lists). Watch **Saving… → Saved**, then refresh: the formatting persists.
2. Click **Import file** and choose `demo-files/meeting-notes.md` or `project-brief.docx` from the repo. It becomes an editable doc. Other file types are rejected.
3. Click **Share**, choose **Carol** → **Can view**.
4. In a **private window**, sign in as **Carol**. The doc is under **Shared with me** and is **read-only**, with no toolbar.
5. As Alice, change Carol to **Can edit**. Carol refreshes and can now edit.
6. *(Optional)* Open the same doc as Alice and as Bob. Bob edits first, then Alice edits: Alice gets a **conflict banner** instead of silently overwriting Bob's work.

## What's included

| File / folder | Contents |
|---|---|
| `README.md` | Overview, features, local setup and run, tests, deployment, limitations, next steps |
| `ARCHITECTURE.md`, `docs/architecture.png` | Architecture note + diagram: system shape, data model, key decisions and tradeoffs, priorities |
| `AI_WORKFLOW.md` | AI tools used, where they helped, what was changed or rejected, how it was verified |
| `PLAN.md` | Up-front plan: scope, stack, roadmap and task split, checkpoints, risks |
| `SUBMISSION.md` | This file |
| `VIDEO_URL.txt` | Walkthrough video link |
| `app/` | FastAPI backend: routes, data access and access control, auth, file import |
| `public/` | Frontend (HTML/CSS/JS, Quill editor; no build step) |
| `api/index.py`, `vercel.json` | Vercel deployment entrypoint and routing |
| `tests/` | pytest suite (13 end-to-end API tests) + `.docx` fixture |
| `scripts/smoke.sh` | Smoke test for any running instance (used against the live URL) |
| `demo-files/` | Sample `.md` and `.docx` files for trying the import |
| `requirements*.txt`, `.env.example` | Pinned dependencies; environment template |

Screenshots aren't included because local setup needs no extra steps: three commands, with no database to set up (see README).

## Status

**Working end to end (local and live):**
- Create, rename, edit, autosave, reopen and delete documents
- Rich text: headings, bold, italic, underline, strikethrough, lists, quotes and links
- Import of `.txt`, `.md` and `.docx` (≤ 2 MB) as new documents
- Sharing with viewer or editor roles, changing roles and revoking access
- Owned vs shared views
- Persistence on Turso
- Optimistic-concurrency conflict detection
- Validation and error handling

**Incomplete / deliberately cut:**
- Real-time co-editing (conflicts are detected, not merged)
- Real auth (mocked, signed-cookie sessions)
- Attachments
- Comments
- Version history

**Next 2–4 hours:**
1. Live presence and updates (poll `version` or WebSocket), then CRDT merging (Yjs)
2. Version history with restore
3. Markdown/PDF export
4. Real auth with email invites for new users
5. Playwright browser tests for the editor flows

## Verification

- `pytest`: 13 passed. Covers auth and cookie tampering, formatting round-trip, the full sharing permission matrix, version conflicts, validation, all three import formats and rejected uploads, idempotent seeding, the Vercel path rewrite, and the Turso adapter.
- `./scripts/smoke.sh https://ajaia-docs-omega-rosy.vercel.app`: all 9 checks pass against production.
