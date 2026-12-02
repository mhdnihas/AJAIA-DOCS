# Submission — Ajaia AI-Native Full Stack Developer Assignment

**Candidate:** Muhammed Nihas

## Links

- **Live app:** https://ajaia-docs-omega-rosy.vercel.app
- **Walkthrough video:** see [VIDEO_URL.txt](VIDEO_URL.txt)
- **Source:** this folder (git history included: `git log --oneline`)

## Test accounts

No passwords. Pick a user on the sign-in screen.

- `alice@ajaia.dev`: owns the seeded "Welcome to Ajaia Docs" doc
- `bob@ajaia.dev`: has **editor** access to Alice's welcome doc
- `carol@ajaia.dev`: use her to test new shares (viewer vs editor)

Use two browsers or a private window to be signed in as two users at once.

## What's included

| File / folder | Contents |
|---|---|
| `README.md` | Overview, features, local setup and run, tests, deployment, limitations and next steps |
| `ARCHITECTURE.md` | Architecture note: system shape, data model, key decisions and tradeoffs, priorities |
| `AI_WORKFLOW.md` | AI tools used, where they helped, what was changed or rejected, how it was verified |
| `PLAN.md` | Up-front plan: scope, stack, roadmap and task split, checkpoints, risks |
| `SUBMISSION.md` | This file |
| `VIDEO_URL.txt` | Walkthrough video link |
| `app/` | FastAPI backend (routes, data access, auth, file import) |
| `public/` | Frontend (HTML/CSS/JS, Quill editor) |
| `api/index.py`, `vercel.json` | Vercel deployment entrypoint and routing |
| `tests/` | pytest suite (13 tests) + `.docx` fixture |
| `requirements*.txt` | Pinned Python dependencies |

## Status

**Working end to end:**
- Create, rename, edit, autosave, reopen and delete documents
- Rich text: headings, bold, italic, underline, lists, quotes and links
- Import of `.txt`, `.md` and `.docx` as new documents
- Sharing with viewer or editor roles, changing roles and revoking access
- Owned vs shared views
- Persistence
- Conflict detection
- Validation and error handling

**Incomplete / deliberately cut:**
- Real-time co-editing (conflicts are detected, not merged)
- Real auth
- Attachments
- Comments
- Version history

**Next 2–4 hours:**
1. Live presence and updates
2. Version history with restore
3. Markdown/PDF export
4. Real auth with email invites
5. Playwright UI tests
