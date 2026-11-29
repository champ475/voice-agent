# Voice-controlled loan app (agentic AI prototype)

Architecture, design decisions and alternatives: see [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

Say "change the loan amount to 40,000" and the slider moves. A voice agent (ElevenLabs) calls **tools on an MCP server**; the server updates the loan state and **pushes it to the phone over a WebSocket**. The app embeds no voice SDK; voice lives in an isolated WebView. If voice goes down, the rest of the app keeps working.

```
Phone (Expo app)  ──audio via WebView page──▶  ElevenLabs agent (STT + LLM + TTS)
   ▲   │ REST (touch)                                   │ MCP (HTTPS) tool calls
   │   ▼                                                ▼
   └── WebSocket (live state) ◀──────────  Python backend (FastAPI + FastMCP, mock data)
```

```
loan-voice/
├── backend/        Python: MCP server, REST, WebSocket, voice page, mock loan logic
├── app/            Expo (React Native) Android app
├── elevenlabs/     agent_setup.md: system prompt + dashboard steps
└── render.yaml     one-click deploy config for Render (free)
```

## Why the backend must be hosted
ElevenLabs' servers call your MCP server, so it needs a public HTTPS URL (not `localhost`). The microphone in the WebView also needs HTTPS. Render's free plan does this with no card.

---

## Step 1: Put the project on GitHub
```bash
cd loan-voice
git init && git add . && git commit -m "Loan voice demo"
# create an empty repo on github.com, then:
git remote add origin https://github.com/<you>/loan-voice.git
git branch -M main && git push -u origin main
```

## Step 2: Deploy the backend on Render
1. Sign up at render.com with your GitHub account.
2. **New +** → **Blueprint** → pick the repo → **Apply**. (It reads `render.yaml`.)
   - Prefer manual? **New + → Web Service**, Root Directory `backend`, Build `pip install -r requirements.txt`, Start `uvicorn main:app --host 0.0.0.0 --port $PORT`, plan **Free**, env var `PYTHON_VERSION=3.12.3`.
3. When the deploy is live, note your URL, e.g. `https://loan-voice-backend.onrender.com`.
4. Check it: open `<url>/health`. You should see `{"status":"ok","voice_configured":false}`.

## Step 3: Create the ElevenLabs agent
Follow **`elevenlabs/agent_setup.md`** (system prompt, first message, adding the MCP server at `<url>/mcp`, copying the agent ID).

Then in Render → your service → **Environment** → add `ELEVENLABS_AGENT_ID = agent_...` → save (it redeploys).
`<url>/health` should now say `"voice_configured": true`.

## Step 4: Test voice in a desktop browser first (no app needed)
1. In Chrome open `<url>/voice`, tap the mic, allow the microphone, say **"Set the loan amount to 2 lakh"**.
2. In another tab open `<url>/api/state`, refresh. `"amount"` should be `200000`.
3. `<url>/api/audit` lists every action (`source: voice` or `app`).

If this works, the hard part (voice → MCP → state) is done. If not, see Troubleshooting.

## Step 5: Run the app
```bash
cd app
# edit config.js: set BACKEND_URL to your Render URL
npm install
npx expo start
```
Install **Expo Go** on your Android phone and scan the QR code (phone and laptop on the same Wi-Fi). Tap the mic, say what you like.

## Step 6: Build the APK to share
```bash
npm install -g eas-cli
eas login                       # free account at expo.dev
eas build -p android --profile preview
```
The first run asks to create/link a project: say yes. After the cloud build (typically 10 to 30 minutes on the free plan) you get a download link and QR for the `.apk`. Send that link. Testers allow "Install unknown apps" and install.

## Step 7: Keep the backend awake for evaluators
Render's free service sleeps after ~15 minutes idle and takes up to a minute to wake. Before sharing, open `<url>/health` yourself. For a longer demo window, add a free monitor (e.g. UptimeRobot) that requests `<url>/health` every 5 minutes.

---

## Demo script
| Say | What happens |
|---|---|
| "Change the loan amount to 40,000" | Slider and EMIs update (Milestone 1) |
| "Make it 2 and a half lakh" | Converts to 250000 |
| "Set it to 10 lakh" | Rejected: above the ₹3,50,000 maximum, agent explains the range |
| "Increase it by 25 thousand" | Relative change |
| "Show me details about this offer" | Details screen opens, agent summarises (Milestone 2) |
| "Show the 24 month offer details" | Opens the other offer |
| "Go back" / "Show all offers" | Navigation |
| "Which offer is cheaper?" | Compares interest and EMI |
| "What is an EMI?" | Explains the term |
| "Continue" / "Exit" | **Confirmation dialog**; nothing happens until you say yes or tap Confirm |
| "Start over" | Resets the demo |

## Tools exposed over MCP (`backend/mcp_server.py`)
`get_loan_state`, `set_loan_amount`, `adjust_loan_amount`, `select_offer`, `open_offer_details`, `show_all_offers`, `go_back`, `compare_offers`, `explain_term`, `request_continue`, `request_exit`, `confirm_pending_action`, `cancel_pending_action`, `back_to_offers`, `reset_demo`.

## Agentic design points worth mentioning to the recruiter
- **MCP for decoupling:** the app has no voice dependency; it works normally over REST if the agent or ElevenLabs is down.
- **Server is the source of truth:** touch and voice both go through the same functions and the same state, then broadcast over WebSocket, so the UI can't drift from what the agent believes.
- **Guardrails live in code, not the prompt:** range and step validation, relative-change checks, actions blocked after approval or exit.
- **Two-step confirmation for high-risk actions:** `request_*` does nothing; only `confirm_pending_action` executes, and only if a request is pending (60-second expiry). A confirm without a request does nothing, and a voice confirm within 3 seconds of the request is rejected, so the agent cannot request and confirm in one turn (both tested). Set `STRICT_TAP_CONFIRM=1` on the server to make approvals tap-only.
- **Voice-shaped tool results:** short sentences with amounts in lakh/thousand, and a `FAILED:` prefix so the model explains errors instead of pretending success.
- **Auditable:** `/api/audit` and the on-screen "activity" lines show each tool call and its source.
- **Honest limits:** the agent is public (anyone with the APK uses your free minutes). Production would use signed URLs per session, auth on the MCP server, and per-user state.

## Run the backend locally (optional)
```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --port 8000
python smoke_test.py          # plays the agent + phone, checks all 15 tools and the guardrails
```
Local runs can't take voice (ElevenLabs can't reach localhost; the WebView needs HTTPS). Use a tunnel such as `cloudflared tunnel --url http://localhost:8000` if you want that.

## Troubleshooting
| Symptom | Fix |
|---|---|
| App stuck on "Connecting to the server" | Render is waking up (up to ~1 min), or `BACKEND_URL` in `app/config.js` is wrong or has a trailing slash |
| ElevenLabs lists no tools for the MCP server | URL must end in `/mcp`; choose **Streamable HTTP**; check `<url>/health` works |
| Agent talks but nothing changes | Agent page → Tools: is the MCP server attached and saved? Check `<url>/api/audit` |
| Voice panel: "Voice not set up" | `ELEVENLABS_AGENT_ID` missing in Render env |
| "Microphone is blocked" | Android Settings → Apps → Loan Voice Demo → Permissions → Microphone |
| Voice panel stays on "Connecting…" | Try `<url>/voice?conn=webrtc` in Chrome; if that works, change the default in `backend/main.py`. Last resort: load `/voice-widget` (ElevenLabs stock widget) in `VoicePanel` |
| Agent runs out of voice minutes | Free-tier limit reached; wait for reset or use another account |
| "40,000" is rejected | The mock minimum is ₹10,000 (`MIN_AMOUNT` in `backend/loan.py`); the real screen shows ₹50,000. The tool description is generated from the same constants, so re-sync the ElevenLabs MCP tool list if you change them |
