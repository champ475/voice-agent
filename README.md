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
tenants/loan_app/    customer 1: backend (own data and rules, manifest.json), Expo app
tenants/pay_app/     customer 2: backend (mock UPI wallet, manifest.json), Expo app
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

## Setup, start to finish (Railway)
Do the steps in order. Total time about 45 minutes. You need: a GitHub repo with this code pushed, a Railway account, an ElevenLabs account, an Expo account (free), Node 18+ and Python 3.11+.

### Step 0. Run the tests locally (optional, 2 minutes)
See "Run the tests" above. Green means the code is fine before you deploy.

### Step 1. Push the repo
```bash
git push origin main
```

### Step 2. Deploy the platform on Railway
1. Railway -> **New Project** -> **Deploy from GitHub repo** -> pick this repo. Railway creates one service. Rename it `voice-platform`.
2. Service -> **Settings**:
   - **Root Directory**: `platform`
   - **Custom Start Command**: `uvicorn gateway.main:app --host 0.0.0.0 --port $PORT`
   - **Healthcheck Path**: `/health`
   - **Networking** -> **Generate Domain**. Copy the URL, e.g. `https://voice-platform-production.up.railway.app`.
3. Service -> **Variables**:

| Variable | Value |
|---|---|
| `TENANT_KEYS` | `loan=<secret1>,pay=<secret2>` (make up two long random strings, e.g. `openssl rand -hex 24`) |
| `PLATFORM_SECRET` | another long random string (signs session and confirmation tokens; keep it stable) |
| `PUBLIC_URL` | the platform URL from above (no trailing slash) |
| `ELEVENLABS_AGENT_ID` | fill in after Step 4 |
| `ELEVENLABS_API_KEY` | optional: only for a private agent (signed URLs) |

4. Open `<platform-url>/health`: it must return `ok`.

### Step 3. Deploy the two tenant backends on Railway
Same project -> **New** -> **GitHub Repo** (same repo) twice. For each service:

| | Loan backend | Pay backend |
|---|---|---|
| Name | `loan-backend` | `pay-backend` |
| Root Directory | `tenants/loan_app/backend` | `tenants/pay_app/backend` |
| Custom Start Command | `uvicorn main:app --host 0.0.0.0 --port $PORT` | same |
| Healthcheck Path | `/health` | `/health` |
| Domain | Generate Domain | Generate Domain |
| `PLATFORM_URL` | the platform URL | the platform URL |
| `PLATFORM_TENANT_KEY` | `<secret1>` (the `loan=` value) | `<secret2>` (the `pay=` value) |

Check each: `<backend-url>/health` must show `"platform_registered": true`. If it shows false, the platform URL or the key is wrong. Fix the variable; Railway redeploys.

### Step 4. Create the shared ElevenLabs agent (once)
Follow [`platform/agent/agent_setup.md`](platform/agent/agent_setup.md):
1. Create an agent, first message `{{first_message}}`.
2. Paste `platform/agent/base_prompt.md` as the system prompt.
3. Add the 9 client tools from `platform/agent/tools.json` (all parameters are strings, "wait for response" on).
4. Copy the agent id into `ELEVENLABS_AGENT_ID` on the platform service (Railway redeploys).

### Step 5. Point the apps at the backends
Edit `BACKEND_URL` (no trailing slash):
- `tenants/loan_app/app/config.js` -> loan backend URL (it still has an old URL, change it)
- `tenants/pay_app/app/config.js` -> pay backend URL

### Step 6. Build the two APKs
```bash
bash platform/sdk/sync.sh                      # copies the host SDK into both apps (already done in the repo)
npm install -g eas-cli && eas login
cd tenants/loan_app/app && npm install && eas build -p android --profile preview
cd ../../pay_app/app    && npm install && eas build -p android --profile preview
```
`eas build` prints a download link for each APK. Install both on the phone (`com.demo.loanvoice`, `com.demo.payvoice`). To try without building: `npx expo start` in an app folder and open it in Expo Go.

### Step 7. First device test (also verifies the vendor assumptions)
See the next section, then run the demo script below.

## Why the device checklist (`docs/SPIKES.md`) exists
The code was built and tested without an ElevenLabs account or a phone. Five behaviours of the vendor and of Android could only be read from documentation, not run: how the agent accepts tool parameters (S1), whether the `{{...}}` prompt placeholders are filled per conversation (S2), whether live screen updates reach the agent (S3), signed URLs for a private agent (S4), and whether tool calls round-trip inside the Android WebView (S5). The 50 tests cannot prove these because they replace ElevenLabs and the phone with fakes. Each one has a safe fallback in the code, so a "no" costs a small change, not a redesign, but you want to find out on day one. It takes about 15 minutes:
1. Agent saves with the 9 all-string tools (S1).
2. Start a conversation; in the log the placeholders are replaced by text (S2).
3. Open voice in an app; the page log shows `contextual update sent` (S3) and the result of a tool call (S5).
4. Optional: set `ELEVENLABS_API_KEY` on the platform; voice still connects (S4).
Tick the boxes in `docs/SPIKES.md`. If one fails, the table there says what to change.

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
| Railway deploy fails to start | Root Directory or Custom Start Command not set on that service (each service needs its own, see Steps 2 and 3) |
| Sessions break after a platform redeploy | Set `PLATFORM_SECRET`; without it a new random secret is used on every start |
| "Microphone is blocked" | Android Settings, Apps, the app, Permissions, Microphone |
