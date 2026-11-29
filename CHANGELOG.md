# Changelog

Every change to this project is recorded here, newest first.
Format: `YYYY-MM-DD HH:MM (IST, +05:30)` — short description — files touched.
Entries before 2026-11-30 were reconstructed from git history (commit time).

## 2026-11-30

- **03:2x** — Phase 1 (spikes). Could not run the ElevenLabs spikes (no API key or device in this session). Wrote `docs/SPIKES.md`: five vendor assumptions (S1–S5), the safe default the build uses for each (all-string params, `get_context` fallback, optional contextual update, optional signed URL, page-side 8 s timeout) and a 15-minute verification checklist for the first device test. Dropped `setup_agent.py` (unverified vendor API code) in favour of a manual `agent_setup.md`; dropped `format.js` (tenant handlers compose spoken text). — `docs/SPIKES.md`
- **03:13** — Phase 0 (docs). Wrote `docs/ARCHITECTURE.md` v2 (generic multi-tenant voice platform: manifest, 9 generic tools, client-tool path via `/v1/invoke`, platform-owned confirmation, signed sessions) and `docs/IMPLEMENTATION_PLAN.md` (phases 0–7). Archived the old design as `docs/ARCHITECTURE_v1_prototype.md`. Decisions: client tools in voice page (Path A), client execution only, PayTM-style second app, one shared agent, three separate services, two APKs. — `docs/ARCHITECTURE.md`, `docs/ARCHITECTURE_v1_prototype.md`, `docs/IMPLEMENTATION_PLAN.md`
- **01:04** — Added this `CHANGELOG.md`. Rule from now on: every change gets an entry with date and time. — `CHANGELOG.md`

## 2026-11-29

- **22:55** (`93065c8`) — Fixed voice tool bugs, fixed UI layout, added the software design document. — `README.md`, `app/App.js`, `app/app.json`, `backend/loan.py`, `backend/main.py`, `backend/mcp_server.py`, `backend/smoke_test.py`, `docs/ARCHITECTURE.md`, `elevenlabs/agent_setup.md`

## 2026-11-27

- **01:26** (`2474a66`) — Voice page diagnostics. — `app/App.js`, `backend/static/voice.html`, `package-lock.json`
- **01:10** (`5d2599a`) — Voice page: try WebRTC first, plus diagnostics. — `app/package.json`, `app/package-lock.json`
- **00:48** (`35c6b66`) — App fixes (voice WebView, config). — `app/App.js`, `app/config.js`, `backend/static/voice.html`

## 2026-11-26

- **10:45** (`61804d3`) — Initial loan voice demo: Expo app, FastAPI backend, FastMCP tools, ElevenLabs agent setup, Render config. — all files
