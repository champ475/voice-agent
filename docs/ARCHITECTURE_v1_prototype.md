# Voice-Controlled Loan Assistant: Software Design Document

| | |
|---|---|
| **Status** | Prototype (working demo) |
| **Scope** | Add a voice agent to an existing fintech loan-offer screen without embedding a vendor SDK |
| **Stack** | Expo / React Native (Android), FastAPI, FastMCP, ElevenLabs Agents, Railway |

## 1. Problem and goals

A loan applicant should be able to say *"change the loan amount to 40,000"*, *"show me details about this offer"* or *"go back"* and see the app do it.

**Hard constraint.** A fintech cannot ship a third-party voice SDK inside its app: the SDK would sit in the app's process next to customer data, and an outage or crash in it could take the whole app down. The voice feature must therefore be **loosely coupled**: if it fails, only voice fails.

**Goals**
1. Working end-to-end demo for the minimum tasks (change amount, view offer details, navigate).
2. Every action the app supports by touch is also available by voice, through one shared code path.
3. Guardrails enforced in code, not only in the prompt.
4. Latency and security thinking documented as a path to production.

**Non-goals (prototype):** real lending data, real authentication, multi-user scale, regulated call recording.

## 2. Architecture

```
                         ┌──────────────────────── ElevenLabs cloud ─────────────────────────┐
  Microphone / speaker   │  STT  ──►  LLM (system prompt + tool schemas)  ──►  TTS            │
        │  audio         └─────────────────────────────────┬──────────────────────────────────┘
        ▼  (WebRTC / WS)                                   │ MCP over HTTPS (tool calls)
┌───────────────────────────────┐                          ▼
│ Phone: Expo app               │            ┌──────────────────────────────────────────────┐
│                               │            │ Backend (FastAPI, one process)               │
│  Loan UI (native, pure view)  │  REST      │                                              │
│  ─ slider, +/-, offer cards ──┼──────────► │  /api/*   REST  ─┐                           │
│  ─ details / all-offers       │            │                  ├─►  hub.act() ─► LoanSession│
│  ─ confirm dialog, result     │  WebSocket │  /mcp     MCP  ──┘     (validate, mutate,    │
│                               │ ◄───────── │                         audit)               │
│  Voice panel = WebView ───────┼─ loads ──► │  /ws      state push ◄── broadcast()         │
│  (isolated, no SDK in app)    │  /voice    │  /voice   page that talks to ElevenLabs      │
└───────────────────────────────┘            └──────────────────────────────────────────────┘
```

### 2.1 Components

| Component | Responsibility | File |
|---|---|---|
| **Loan UI** | Renders server state. Holds no business rules; every touch calls the REST API. | `app/App.js` |
| **Voice panel** | A WebView loading `/voice`, which runs the ElevenLabs client. The app has no voice dependency; closing or crashing the panel does not affect the loan screen. | `app/App.js`, `backend/static/voice.html` |
| **LoanSession** | Single source of truth: amount, selected offer, screen, pending confirmation, audit log. Pure Python, no I/O. All validation lives here. | `backend/loan.py` |
| **hub.act()** | One function that runs an action, then broadcasts the new state. Used by both REST and MCP. | `backend/hub.py` |
| **MCP server** | Exposes 15 tools. Descriptions are what the LLM reads to choose a tool. | `backend/mcp_server.py` |
| **REST + WebSocket** | Touch actions in; live state out to every connected phone. | `backend/main.py` |
| **Voice agent** | ElevenLabs-hosted STT, LLM and TTS. Calls MCP tools; speaks the tool result. | `elevenlabs/agent_setup.md` |

### 2.2 Planes

- **Voice plane.** Audio flows phone ⇄ ElevenLabs directly. The backend never touches audio.
- **Control plane.** ElevenLabs → MCP → `LoanSession`. This is the only way voice changes anything.
- **UI-sync plane.** `LoanSession` → WebSocket → phone. The UI updates because the *state* changed, not because the app was told what the agent did. Touch and voice therefore cannot drift apart.

### 2.3 Sequence: "Change the loan amount to 40,000"

1. Phone mic → ElevenLabs (STT) → text.
2. LLM picks `set_loan_amount(amount_inr=40000)` from the tool list.
3. ElevenLabs POSTs the call to `/mcp` (stateless streamable HTTP).
4. `act()` runs `LoanSession.set_amount`: range check, snap to step, update, write audit entry.
5. `broadcast()` pushes the full state over `/ws`; the slider and EMIs re-render.
6. The tool returns a sentence written to be spoken ("Loan amount set to 40 thousand rupees. Offers are now …"); the LLM reads it out through TTS.

### 2.4 High-risk actions (approve / exit)

`request_continue` and `request_exit` change nothing; they create a **pending** confirmation (60 s expiry) and return the question to ask. Only `confirm_pending_action` executes. The server enforces:
- confirm with nothing pending does nothing;
- a **voice** confirm within 3 s of the request is rejected, so the agent cannot request and confirm in one turn and must ask the user and wait. Screen taps are exempt;
- any other state-changing action clears the pending request;
- `STRICT_TAP_CONFIRM=1` makes approval tap-only.

## 3. Key design decisions and alternatives

| Decision | Chosen | Alternatives considered | Why |
|---|---|---|---|
| **Integration** | MCP server, voice in an isolated WebView | Vendor SDK in the app; vendor widget only | An SDK shares the app's process and data and its outage can crash the app. MCP keeps the blast radius to one feature. |
| **Tool protocol** | MCP (streamable HTTP) | Plain webhook tools; custom function-calling API | MCP is vendor-neutral: the same server works with another voice vendor or LLM host. Tools are self-describing. |
| **State sync** | Server state + WebSocket push | Agent returns UI commands to the app; polling only | One source of truth. No client logic to keep in step with the agent. |
| **Voice vendor** | ElevenLabs Agents | Bolna, Vapi, Retell, DIY (Deepgram + LLM + TTS) | Free tier, first-class custom MCP support, low setup effort. DIY gives control but costs latency tuning time. |
| **Where validation lives** | Server code | System prompt | The model can be talked out of a prompt rule; it cannot skip a Python check. |
| **MCP hosting** | Stateless, mock single-user | Per-session state | Survives free-tier restarts. Per-session state is the first production step (§5). |

### 3.1 A2UI (Agent-to-User Interface) assessment

A2UI is Google's open protocol in which an agent sends a **declarative description of a UI** (a component tree as JSON) that the client renders using its own native components from an allow-listed catalog, instead of sending HTML or code.

- **Good fit when** the agent must *generate* screens that do not exist yet (for example a personalised comparison table or a form built on the fly) and the host app has a trusted component catalog.
- **Not a fit here** because the screen is fixed and already built; the need is to *drive* it, not *create* it. MCP tools plus server-pushed state do that with less surface area.
- **Where it could be added later:** the agent answering "compare these offers" with a rendered comparison card, or a rich confirmation card, mapped to the app's existing components. Voice tool results would stay as spoken text.
- A2UI is young; confirm current spec and renderer support for React Native before committing.

## 4. Failure modes and resilience

| Failure | Behaviour |
|---|---|
| ElevenLabs down / minutes exhausted | Voice panel shows "Voice is unavailable… the rest of the app still works"; touch continues via REST. |
| Mic permission denied | App explains why, offers *Try again* or *Open settings* (if blocked), and keeps working by touch. |
| Backend asleep / restarting | App shows a connecting screen, retries the WebSocket with backoff and polls every 5 s. |
| Agent hallucinates a value | Server rejects out-of-range or unknown input with a `FAILED:` message the agent must explain; state is unchanged. |
| Agent tries to approve unprompted | Blocked by the pending-confirmation and 3-second rules. |
| Result screen reached by mistake | *Back to offers* / *Resume application* restores the session; the Back key does the same after approval. |

## 5. Production roadmap

**Security**
- Authenticate `/mcp` and the REST API; bind each ElevenLabs conversation to a signed session or user id.
- Per-user, per-session state (today: one global session).
- Signed, short-lived agent URLs instead of a public agent id; rate limiting on every endpoint.
- Bundle the ElevenLabs client instead of loading it from a public CDN.
- Treat tool results as data, never as instructions; keep PII out of prompts, logs and the audit trail.
- Persistent, tamper-evident audit log with user id, tool, arguments and result.

**Latency** (budget: speech end → first spoken word under ~1.5 s)
- Use a fast small LLM, short tool results, and keep MCP in the same region as the voice vendor.
- Optimistic UI for taps; stream TTS; log per-stage timings (STT, LLM, MCP, TTS).

**Reliability and quality**
- Run the smoke test in CI against a local server; add component tests for the app.
- Health checks, alerts on tool error rate, and a feature flag to hide voice if it degrades.
- Hindi / Hinglish agent and accessibility labels for Indian users.

**Capabilities to add cheaply:** `get_offer_info` (answer without navigating), set amount and tenure in one call, "cheapest EMI" selection, affordability ("I can pay ₹12,000 a month"), prepayment calculator, repayment schedule screen.

## 6. Testing

- `backend/smoke_test.py` plays the voice agent (MCP client) and the phone (WebSocket) against any base URL and checks all tools, range limits, rounding, the confirmation rules (including the same-turn block) and live state push.
- Manual: touch flows verified on a physical Android device (Samsung SM-G781B); the voice path needs an active ElevenLabs agent.
