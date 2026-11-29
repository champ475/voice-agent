# Implementation Plan (v2)

Source of truth for scope: `ARCHITECTURE.md`. Every phase ends with tests and a dated entry in `CHANGELOG.md`.

## Target layout
```
platform/gateway/   main.py manifest.py policy.py session.py confirm.py audit.py store.py
platform/voice/     voice.html tools.js
platform/sdk/       bridge.js  rn/VoiceDock.js  rn/bridge.js  format.js
platform/agent/     base_prompt.md  tools.json  setup_agent.py
platform/tests/
tenants/loan_app/   backend/  manifest.json  app/
tenants/pay_app/    backend/  manifest.json  app/
```

## Phases

| # | Phase | Output | Exit check |
|---|---|---|---|
| 0 | Docs (done) | `ARCHITECTURE.md` v2, this plan, v1 archived | Reviewed |
| 1 | Spikes (documented with safe defaults; to be verified on device) | S1 client-tool param types (object vs JSON string); S2 dynamic variables work without overrides; S3 contextual update reaches the agent; S4 signed URL; S5 client-tool round trip and timeout inside the Android WebView | Each answered yes/no; plan adjusted |
| 2 | Platform core (done) | Manifest model, JWT sessions, `/v1/sessions`, `/bootstrap`, `/invoke`, `/complete`, policy, confirmation engine, audit, `SessionStore` | Unit tests green |
| 3 | Voice page and SDK (done) | Generic `/voice`, tool shim, bridge (web and RN), context push, pending events | Headless page test |
| 4 | Agent (done; manual setup guide, no script) | Base prompt, 9 tool definitions, `setup_agent.py`, updated agent doc | Agent lists 9 tools |
| 5 | Loan refit (done) | Backend stripped of MCP, voice and pending logic; manifest; app handlers; `/api/voice-session` | Same demo behaviour by voice and touch |
| 6 | PayTM tenant (done) | Mock backend, PayTM-style Expo app, manifest, handlers | `git diff` shows no change under `platform/` |
| 7 | Deploy and test (config and docs done; deploy, APK builds and device test are yours) | Three services, two APKs, README, final docs | Device test of both apps on one agent |

## PayTM app scope (mock, no real payments)
Home with balance card (reveal behind a mock PIN), Scan QR (mock camera screen), Send to mobile number (number, amount, note, confirm, mock UPI PIN, result), transaction history, account/bank screen.

## Guardrails
- No edits under `platform/` during phase 6; enforced by a boundary test and a diff check.
- Tool definitions change only in `platform/agent/tools.json` and only with a contract-test update.
- PIN, OTP and passwords are never handled by voice.
