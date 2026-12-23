# Blackbox — Architecture

## Overview

Blackbox is a local-first, Windows desktop classroom-intelligence app. A capture device (Pi Zero W) streams audio and whiteboard photos into a FastAPI backend running on the teacher's machine. The backend transcribes audio locally (faster-whisper), extracts formulas/diagrams/notes from board images, embeds everything, and serves a grounded RAG chat plus auto summaries to an Electron + Next.js renderer.

## Process & data boundaries

```
Pi Zero W                      Teacher machine (Electron + FastAPI)
-------                        --------------------------------------
picamera  photo q20s ─────────▶ POST /ingest/image   SQLite + ChromaDB under %APPDATA%/Blackbox
arecord   60s WAV q60s ───────▶ POST /ingest/audio   faster-whisper STT (local)
                                        sentence-transformers embeddings
                                        RAG: FTS5 + ChromaDB hybrid (RRF)
                                        Demo LLM (or Gemini/OpenAI/Anthropic)
                                              │
                                              ▼
                                        Electron frameless window
                                        Next.js static export (frontend/out)
                                        Ask / transcript / summary / archive / teacher
```

## Backend (`backend/app`)

* `main.py` — `create_app()`, lifespan (seed + job worker + embedding warmup), `/health`, `/api/meta`, CORS, routers
* `config.py` — `Settings` (pydantic-settings, `BLACKBOX_*` env prefix), data dir default `%APPDATA%/Blackbox/`
* `deps.py` — auth (`require_teacher`, `require_local_admin`), device auth (`X-Device-Key`)
* `models/schemas.py` — Pydantic v2 request/response contracts
* `services/` — `db` (sqlite3), `jobs` (durable queue + WS broadcast), `lecture_service`, `retrieval` (hybrid RRF), `chunking`, `indexing`, `citations`, `summary`, `rag`, `stt` (faster-whisper + fixtures), `vision`, `providers` (demo/external), `sharing`
* `routers/` — `auth`, `lectures`, `ask`, `search`, `teacher`, `settings`, `devices`, `ingest`, `simulations`, `share`, `ws`, `main`
* `seed/` — 3 demo lectures, 2 seeded accounts, 1 fixture device, 124 chunks/vectors

## Auth & authorization

* Local accounts (student/teacher) stored in SQLite; passwords argon2-hashed; sessions are token-based.
* Login/register use a regex validator (`.local` demo emails are rejected by strict `EmailStr`).
* `require_teacher` guards settings, devices, teacher analytics, share, simulation.
* `require_local_admin` (loopback / `dev_mode` / `X-Blackbox-Desktop: 1`) guards device management.
* API keys entered in Settings live **only in process memory** (never on disk); `safeStorage` (DPAPI) planned.

## Retrieval & citations

* Hybrid: FTS5 keyword + ChromaDB semantic, combined with Reciprocal Rank Fusion (RRF).
* `min_semantic_similarity` floor (0.30 sentence-transformers / 0.22 hash) keeps nonsense queries from returning semantic-only hits; keyword hits always kept.
* Every RAG answer carries `sources[]` with `timestamp_ms`, `timestamp`, `kind`, `lecture_title`, `quote`.
* Refusals return `answered=false`, `topic="Outside lecture scope"`, empty sources — exact string `"This wasn't covered in the lecture"`.

## Frontend (`frontend/`)

* Next.js 16 + React 19, static export, hash routing (`#/understand/{id}`, `#/record`, …)
* Design: Geist 400/500/600/700, Material Symbols Outlined, warm monochrome, light theme only, frameless title bar, blob drift only on welcome
* `lib/api.ts` — `X-Blackbox-Desktop: 1` on every request, token in `localStorage` (`blackbox.token`), media URLs get `?token=`
* Views: Understand (timeline + formula/diagram/text cards + audio scrubber), AskPanel (right rail, persists across tabs), AskCenter (question history), Record (live dashboard + simulate), Summarize (PDF/Markdown export), Archive (hybrid search + filters), Teacher (analytics + share), Settings (providers/keys/devices/LAN)

## Capture device (`device/`)

* Pi Zero W client: `picamera` photo every 20 s, `arecord` 60 s chunks, per-device `X-Device-Key`, retry queue, `client_capture_id` deduplication
* Teacher creates devices in Settings → gets `api_key` shown once; rotate/revoke supported

## Packaging

* `npm run dist` → electron-builder NSIS → `dist/Blackbox-Setup.exe`
* Shell spawns `python -m app.main` from the bundled backend (Python on target machine)
* Auto-updater stub; no provider keys hardcoded

## Known limitations (unverified here)

* Real LLM provider calls — no API keys; demo providers used
* Physical Pi Zero W — no hardware; client is a sketch
* Full installer install/run on a clean machine — built but not end-to-end installed
* PyInstaller single-exe backend — not attempted (torch/faster-whisper/chromadb risk)
