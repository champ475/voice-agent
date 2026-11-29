# Voice agent as a service (agentic AI prototype)

A voice assistant that fintech apps can add **without sharing their data and without custom tools per customer**. Two different apps prove it: a loan-offers app and a PayTM-style UPI app, both driven by the **same 9 tools and the same ElevenLabs agent**.

Design, decisions and alternatives: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Build plan: [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md). Every change with date and time: [`CHANGELOG.md`](CHANGELOG.md).

```
 Tenant app (own login, own data)            PLATFORM gateway (generic)                ElevenLabs (1 shared agent)
 ┌───────────────────────────┐              ┌───────────────────────────┐             ┌──────────────────┐
 │ UI + tenant backend       │              │ manifest registry          │             │ STT / LLM / TTS  │
 │ bridge handlers           │◄─postMessage─┤ policy + confirmation      │             │ 9 client tools   │
 │ WebView: /voice page ─────┼─HTTPS───────►│ /v1/invoke, audit          │             └────────▲─────────┘
 └───────────────────────────┘              └───────────────────────────┘                      │ audio + tool calls
                  └────────────── voice page ◄─────────────────────────────────────────────────┘
```

```
platform/            the product: gateway (FastAPI), voice page, host SDK, agent prompt and tool list, tests
tenants/loan_app/    customer 1: backend (own data and rules), manifest.json, Expo app
tenants/pay_app/     customer 2: backend (mock UPI wallet), manifest.json, Expo app
docs/                architecture v2, implementation plan, vendor assumptions (SPIKES), v1 design
```

**The promise, enforced by tests:** the platform has no tenant words in it, tenants cannot define tools, and the second app was added with zero changes under `platform/`.

## Run the tests (no phone, no ElevenLabs needed)
```bash
cd platform
pip install -r requirements.txt pytest
pip install -r ../tenants/loan_app/backend/requirements.txt
python -m pytest -q          # 50 tests: engine, confirmation, contract, and both apps end to end
```
The end-to-end tests start the platform and the tenant backends as **separate processes** and drive them the way the voice page and the app would.

## Deploy (three separate services + two APKs)
Any host that runs Python works (Railway or Render). Create three services from this repo:

| Service | Root directory | Start command | Environment |
|---|---|---|---|
| Platform | `platform` | `uvicorn gateway.main:app --host 0.0.0.0 --port $PORT` | `TENANT_KEYS=loan=<secret1>,pay=<secret2>`, `PLATFORM_SECRET=<random>`, `PUBLIC_URL=https://<platform-url>`, `ELEVENLABS_AGENT_ID=agent_...` (optional `ELEVENLABS_API_KEY` for a private agent) |
| Loan backend | `tenants/loan_app/backend` | `uvicorn main:app --host 0.0.0.0 --port $PORT` | `PLATFORM_URL=https://<platform-url>`, `PLATFORM_TENANT_KEY=<secret1>` |
| Pay backend | `tenants/pay_app/backend` | `uvicorn main:app --host 0.0.0.0 --port $PORT` | `PLATFORM_URL=https://<platform-url>`, `PLATFORM_TENANT_KEY=<secret2>` |

`render.yaml` describes the same three services for Render. Each backend registers its manifest with the platform at start-up; check `<backend>/health` shows `"platform_registered": true`.

## One-time agent setup
Follow [`platform/agent/agent_setup.md`](platform/agent/agent_setup.md): create one agent, paste `base_prompt.md`, add the 9 all-string client tools. The first device test also checks the vendor assumptions listed in [`docs/SPIKES.md`](docs/SPIKES.md).

## Build the two apps
```bash
bash platform/sdk/sync.sh                      # copies the host SDK into both apps (already done in the repo)
cd tenants/loan_app/app && npm install         # edit config.js: BACKEND_URL = loan backend URL
cd ../../pay_app/app && npm install            # edit config.js: BACKEND_URL = pay backend URL
npx expo start                                 # run with Expo Go, or build the APK:
npm install -g eas-cli && eas login && eas build -p android --profile preview
```
Do the build once per app. The two APKs install side by side (`com.demo.loanvoice`, `com.demo.payvoice`).

## Demo script
| App | Say | What happens |
|---|---|---|
| Loan | "Change the loan amount to 40,000" | Slider and EMIs update |
| Loan | "Set it to 10 lakh" | Rejected by the platform, range explained |
| Loan | "Show me details about this offer" / "go back" | Navigation by voice |
| Loan | "Continue" | Agent asks; nothing happens until you say yes or tap Confirm |
| Pay | "What's my balance?" | Agent says to enter your PIN on screen; you tap it; ask again and it reads the balance |
| Pay | "Open the QR scanner" / "Go to payment history" | Navigation by voice |
| Pay | "Send 500 rupees to Rohan" | Agent asks; after yes, the PIN screen opens; you tap the PIN; payment completes (mock) |
| Both | "What can I do here?" | `get_context`: capabilities of the current screen from the manifest |

## Add a new business (what the product promises)
1. Write `manifest.json` (screens, controls, actions, queries, glossary, prompt fragment).
2. Register handlers that wrap the app's own functions (`createRouter`), publish `context`.
3. Add a backend route that mints a voice session with your API key.
4. No platform change, no new tool, no new agent.

## Troubleshooting
| Symptom | Fix |
|---|---|
| App stuck on "Connecting to the server" | Backend waking up (up to ~1 min) or wrong `BACKEND_URL` (no trailing slash) |
| Voice panel: "Voice is unavailable" | `<backend>/api/voice-session` returned an error: check `PLATFORM_URL` / `PLATFORM_TENANT_KEY` and that the platform is up |
| `409 Register your manifest first` | The platform restarted and forgot the manifest; the backend re-registers on the next try, or restart it |
| "Voice not set up" in the panel | `ELEVENLABS_AGENT_ID` missing on the platform |
| Agent talks but nothing happens | Are all 9 client tools added to the agent with the exact names? The page log shows each call and result |
| "I can't see which screen the app is on" | The app has not published `context` yet; the dock sends it on load |
| "Microphone is blocked" | Android Settings, Apps, the app, Permissions, Microphone |
