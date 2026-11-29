# Changelog

Every change to this project is recorded here, newest first.
Format: `YYYY-MM-DD HH:MM (IST, +05:30)` — short description — files touched.
Entries before 2026-11-30 were reconstructed from git history (commit time).

## 2026-11-30

- **03:25** — Phase 4 (shared agent). `platform/agent/base_prompt.md` (one tenant-free prompt with `{{tenant_name}}`, `{{tenant_prompt}}`, `{{capabilities}}` placeholders; rules for get_context first, FAILED handling, tap-only PIN/OTP, confirm-after-user-yes) and `platform/agent/agent_setup.md` (create the agent once, add the 9 all-string client tools, check list). Removed the old loan-specific `elevenlabs/agent_setup.md` (15 MCP tools). Boundary test still green. — `platform/agent/*`, `elevenlabs/agent_setup.md` (removed)
- **03:25** — Phase 3 (voice page + SDK). `platform/voice/voice.html` rewritten as a generic, tenant-free page (moved from `backend/static/voice.html`; `voice_widget.html` removed): reads the session token from the URL fragment, calls `/v1/bootstrap`, starts the ElevenLabs session with dynamic variables and 9 client tools, and runs every call as agent -> `/v1/invoke` -> host app -> result. Handles confirmation (`pending` / `pending_clear` events to the app, tap confirm/cancel back), 8 s host timeout, context push + best-effort `sendContextualUpdate`, WebRTC-then-WebSocket fallback and the existing mic diagnostics. `platform/sdk/rn/voice.js`: host SDK (`VoiceDock` WebView panel, `createRouter`, `requestMic`, result helpers), plus `sdk/README.md` and `sdk/sync.sh` (copies the SDK into each app). New contract test: the page registers exactly the same 9 tools as `tools.json`. Page script syntax-checked with node. 29 tests green. — `platform/voice/voice.html`, `platform/sdk/**`, `platform/tests/test_contract.py`, `backend/static/*` (removed)
- **03:23** — Phase 2 (platform core). New `platform/` service, generic and tenant-free. `gateway/manifest.py` (pydantic manifest: screens, controls, actions, queries, destinations, glossary, context allow-list; cross-reference and high-risk validation; id/label/synonym resolver), `policy.py` (evaluates the 9 tools against manifest + screen: screen scoping with hints, number range/step rounding, choice/toggle/text/pattern coercion, action/query arg validation, context allow-list, `get_context` and capability text), `confirm.py` (platform-owned two-step confirmation: HMAC token bound to the exact call, 60 s expiry, 3 s voice delay, tap exempt, single use, latest-only), `session.py` (HMAC signed session/confirm tokens), `store.py` (replay and latest-pending, in-memory behind a swappable interface), `audit.py` (per-tenant JSONL, never argument values), `registry.py` (tenant keys from env, manifests self-registered via `PUT /v1/manifest`, cached on disk), `main.py` (`/v1/manifest|sessions|bootstrap|invoke|complete|audit|tools`, `/voice`). `agent/tools.json` = the 9 shared client tools (all-string params). 28 tests: policy, confirmation rules, API auth and tenant binding, audit hygiene, and the contract/boundary tests (tool list fixed at 9, tenants cannot define tools, no tenant vocabulary anywhere in `platform/`; the boundary test caught and I fixed three leaks, e.g. a locale word in a tool description). — `platform/**`
- **03:20** — Phase 1 (spikes). Could not run the ElevenLabs spikes (no API key or device in this session). Wrote `docs/SPIKES.md`: five vendor assumptions (S1–S5), the safe default the build uses for each (all-string params, `get_context` fallback, optional contextual update, optional signed URL, page-side 8 s timeout) and a 15-minute verification checklist for the first device test. Dropped `setup_agent.py` (unverified vendor API code) in favour of a manual `agent_setup.md`; dropped `format.js` (tenant handlers compose spoken text). — `docs/SPIKES.md`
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
