# Blackbox — Classroom Intelligence

Windows desktop classroom-intelligence app: **Electron + Next.js static export + FastAPI + SQLite/ChromaDB + local Whisper/embeddings + provider-agnostic vision/LLM + RAG with timestamp citations**, plus a Pi Zero W capture client and seed/demo simulation.

```
npm run dist   →  dist/Blackbox-Setup.exe   (NSIS installer)
```

---

## What it does

Blackbox listens from the back of the room, reads the whiteboard, and turns every lecture into timestamped notes you can ask questions about:

* **Live dashboard** — capture device status, transcript stream, latest board photo
* **Clickable transcript timestamps** — jump to any moment; audio scrubber when real audio exists
* **KaTeX formulas** — render + copy LaTeX, with diagram description/image
* **Auto summary + PDF/Markdown export** — overview, takeaways, key terms, formula sheet
* **Grounded "Ask Your Lecture"** — answers cite sources with timestamps and Jump to moment; exact refusal `"This wasn't covered in the lecture"` when unsupported
* **Hybrid archive search** — keyword + semantic over transcripts/formulas/board notes, with course/date/type filters
* **Teacher view** — most-asked topics, per-lecture question counts, shareable read-only notes
* **Student/teacher local login** — demo accounts pre-seeded

---

## Stack

| Layer | Tech |
|-------|------|
| Shell | Electron (frameless, `app://` static export, spawns backend) |
| Frontend | Next.js 16 + React 19 + TypeScript, Tailwind, static export (`out/`) |
| Styling | Geist 400/500/600/700, Material Symbols Outlined, warm monochrome palette |
| Math | KaTeX |
| Backend | FastAPI, Python 3.11, stdlib `sqlite3`, Pydantic v2 |
| Storage | SQLite (+ FTS5) + ChromaDB under `%APPDATA%/Blackbox/` (dev: `build/dev-data`) |
| STT | faster-whisper `tiny.en` (local, model cached in data dir) |
| Embeddings | sentence-transformers `all-MiniLM-L6-v2` (hash/sqlite fallback) |
| LLM/Vision | Gemini default; OpenAI/Anthropic via env/settings; deterministic demo fallbacks |
| Retrieval | FTS5 + ChromaDB hybrid with RRF, similarity floor |
| Capture | Pi Zero W: picamera photo every 20s + arecord 60s chunks, retry queue |
| Packaging | electron-builder NSIS |

---

## Repo layout

```
blackbox/                     repo root
├── package.json              root scripts: dev / dist
├── frontend/                 Next.js app (static export → frontend/out/)
│   ├── app/                  layout, globals.css, page
│   ├── components/           Welcome, Sidebar, App, TitleBar, Understand, Record,
│   │                         Summarize, AskPanel, AskCenter, Archive, Teacher, Settings
│   └── lib/                  api, types, katex, export, format, clipboard, desktop, hooks
├── backend/                  FastAPI app (app/), tests/, seed/
│   ├── app/                  main.py, config, routers, services, models, deps
│   └── tests/                79 tests (API, seed, OpenAPI, retrieval/citations/auth)
├── desktop/                  Electron shell (src/main.js, src/preload.js, src/shared/ipc.js)
├── device/                   Pi Zero W capture client (stub)
├── docs/                     architecture note, API spec
├── dist/                     nsis installer → Blackbox-Setup.exe
├── build/                    dev data, verify_api.py, scratch scripts
└── resources/                (icons, etc.)
```

---

## Prerequisites

* Windows 10/11
* Node v24 + npm (frontend)
* Python 3.11 (backend) — recommended in a venv: `C:\project\blackbox\.venv`
* No provider API keys required — the local **demo** AI answers everything

---

## Backend setup

From `C:\project\blackbox`:

```powershell
# create + enter venv (Python 3.11)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# install backend deps (already done in this checkout)
pip install -r backend/requirements.txt   # if present

# seed demo data + run (dev data dir)
$env:PYTHONUTF8='1'
$env:BLACKBOX_DATA_DIR='C:\project\blackbox\build\dev-data'
.\.venv\Scripts\python.exe -m backend.app.main --port 8765
```

Health: `http://127.0.0.1:8765/health`  
Meta: `http://127.0.0.1:8765/api/meta`

Backend tests:

```powershell
& .\.venv\Scripts\python.exe -m pytest backend\tests -q   # 79 passed
```

Export OpenAPI:

```powershell
.\.venv\Scripts\python.exe -m backend.app.main --export-openapi docs/api/openapi.json
```

---

## Frontend

From `C:\project\blackbox\frontend`:

```powershell
npm install        # already done
npm run build      # → frontend/out/ (static export)
npx tsc --noEmit   # typecheck
```

The static export resolves the API base to `http://127.0.0.1:8765` and sends `X-Blackbox-Desktop: 1` on every request.

---

## Demo (no keys needed)

1. Start the backend (seeded with 3 lectures).
2. Open the app (Electron) or `frontend/out/index.html`.
3. Sign in with one click:
   * **Student**: `student@blackbox.local` / `student123` (Alex Rivera)
   * **Teacher**: `teacher@blackbox.local` / `teacher123` (Prof. Maya Chen)
4. Open "Operating Systems · Lecture 14: Memory & Paging" — 72 transcript segments, 18 formulas (incl. EAT), 4 board captures.
5. Click a timestamp → the moment highlights; click "Copy LaTeX" on a formula.
6. Open **Ask Your Lecture** → "When was Belady's anomaly mentioned?" → grounded answer with `[36:05]` source + **Jump to moment**.
7. Try **"What is the capital of France?"** → exact refusal: *"This wasn't covered in the lecture"*.
8. **Summary** → Generate → Export PDF / Markdown.
9. **Archive** → search "effective access time", filter by course/type/date.
10. **Teacher** → most-asked topics, per-lecture counts, share link (revocable).
11. **Settings** → providers, keys (session-only), test connection, LAN host.
12. **Simulate device** (teacher) → replays bundled captures through the real pipeline.

---

## Pi Zero W capture client

`device/` holds the intended Pi client (no physical Pi available in this environment, so it's a sketch):

* `picamera` still photo → `POST /ingest/image` every 20 s
* `arecord` 60 s WAV chunk → `POST /ingest/audio` every 60 s
* Each upload carries `lecture_id`, `captured_at` (ISO-8601) and the per-device `X-Device-Key`
* Client-side retry queue for offline periods; deduplication via `client_capture_id`

Device keys are created in **Settings → Capture devices** (teacher only) and returned **once** (`api_key`). They can be rotated or revoked anytime; nothing is hardcoded.

Backend device auth: `X-Device-Key` header (`deps.get_device`).

---

## Packaging

```powershell
cd C:\project\blackbox
npm run dist   # electron-builder → dist/Blackbox-Setup.exe (NSIS, x64 + ia32)
```

* Output: `dist/Blackbox-Setup.exe` (NSIS installer, per-user, changeable install dir, desktop + start-menu shortcuts)
* The installer bundles Electron + the frontend static export + the FastAPI backend source.
* On first run the shell spawns `python -m app.main` from the bundled backend (Python must be present on the target machine; PyInstaller single-exe backend packaging is a known risk with the torch/faster-whisper/chromadb stack and is not used here).
* Auto-updater is a stub (no update server wired).

---

## Verified vs unverified

**Verified**
* Backend: 79 tests pass (`backend/tests`)
* All 26 API-contract checks the frontend relies on (login, lectures, detail, ask answerable/refusal/all-scope, search, filters, teacher analytics, settings, devices, simulation, meta, health)
* Frontend: `tsc --noEmit` clean, `npm run build` → `frontend/out/`
* Browser QA: sign-in, lecture list, Understand transcript/formulas/board + KaTeX + Copy LaTeX, Ask answer + source + Jump to moment, summary UI
* `npm run dist` → `dist/Blackbox-Setup.exe` builds; unpackaged app launches

**Unverifiable in this environment**
* Real Gemini / OpenAI / Anthropic calls (no API keys) — demo providers used
* Physical Pi Zero W (no hardware) — client is a stub
* Full installer install/run on a clean machine (built but not end-to-end installed)
* PyInstaller single-exe backend (not attempted — heavy AI stack risk)

---

## Architecture

See `docs/architecture.md` and `docs/api/openapi.json` (generate with `--export-openapi`).
