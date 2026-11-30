# Voice Agent as a Service: Architecture v2

| | |
|---|---|
| **Status** | Implemented as a prototype on 2026-11-30 (see `IMPLEMENTATION_PLAN.md`); 50 automated tests; vendor assumptions still to be confirmed on a device (`SPIKES.md`) |
| **Supersedes** | `ARCHITECTURE_v1_prototype.md` (single loan app, domain logic inside the platform) |
| **Scope** | A voice assistant that fintech apps embed without sharing data and without custom tools per customer |
| **Proof apps** | Loan offers app and a PayTM-style UPI app, two APKs, two backends, **the same 9 tools and the same agent** |

## 1. Problem and goals

The company sells voice control as a service to fintech apps. Two hard rules:

1. **No direct access to tenant data.** A fintech will not let a third party read its database or call its APIs with customer credentials.
2. **No per-tenant tools or platform changes.** Onboarding a business must be configuration, not engineering.

v1 proved the voice loop but broke both rules: `loan.py` (state and rules) lived in our backend, and `mcp_server.py` hard-coded 15 loan tools. v2 fixes that.

**Core idea:** the platform holds no tenant data and no tenant logic. It holds a *declaration* of what each app can do (the manifest) and one generic engine that validates, confirms and audits calls. The app executes everything itself.

## 2. Architecture

```
 Tenant mobile app (own login, own data)        PLATFORM gateway (generic, no tenant words)      ElevenLabs (one shared agent)
 ┌────────────────────────────────┐            ┌─────────────────────────────────────┐          ┌─────────────────────┐
 │ Native UI + tenant backend     │            │ POST /v1/sessions   (tenant API key) │          │ STT / LLM / TTS      │
 │ Bridge handlers: thin wrappers │            │ GET  /v1/bootstrap  (session token)  │          │ 9 generic client     │
 │   over the app's own functions │            │ POST /v1/invoke     (policy, audit)  │          │ tools + base prompt  │
 │ ┌──────────────────────────┐   │ postMessage│ POST /v1/complete   (audit, async)   │          │ + dynamic variables  │
 │ │ WebView: platform /voice │◄──┼────────────┤ manifest registry, confirm engine    │          └──────────▲──────────┘
 │ │ ElevenLabs client + shim │───┼─HTTPS──────►                                       │                     │ WebRTC audio and
 │ └──────────────────────────┘   │            └─────────────────────────────────────┘                     │ client-tool calls
 └────────────────▲───────────────┘                                                                        │
                  └───────────────────── voice page ◄───────────────────────────────────────────────────────┘
```

One tool call, end to end:
1. The agent calls a client tool; ElevenLabs delivers it to the voice page over the data channel.
2. The page sends `POST /v1/invoke {tool, args, context}`. The gateway validates against the tenant manifest and the current screen, applies the risk policy, and writes an audit entry.
3. The gateway answers `execute {kind, id, args}` (or a confirmation request, or a rejection with a hint).
4. The page passes the call to the host app through `postMessage`. The app's handler runs the tenant's **own** function with the user's **own** session.
5. The handler returns `{status, spoken, context_patch}`. The page returns `spoken` to the agent and reports to `/v1/complete` without waiting.

One awaited gateway round trip per tool call.

### 2.1 Components

| Component | Responsibility | Location |
|---|---|---|
| **Gateway** | Sessions, manifest registry, validation, risk and confirmation engine, audit. Stateless apart from two tiny keys behind `SessionStore`. | `platform/gateway/` |
| **Voice page** | Generic WebView page: starts the ElevenLabs session, hosts the tool shim, relays to the host app. Contains no tenant text. | `platform/voice/` |
| **Bridge SDK** | ~100 lines on the host side: `register(handler)`, `publishContext(ctx)`, `onPending(cb)`, formatting helpers. Open and auditable, unlike a vendor SDK. | `platform/sdk/` |
| **Agent assets** | One base prompt, the 9 tool definitions, a setup script. | `platform/agent/` |
| **Tenant app and backend** | All business data, UI state and rules. Registers handlers. | `tenants/<name>/` |
| **Manifest** | The only tenant-specific artifact the platform reads. | `tenants/<name>/backend/manifest.json` |

### 2.2 Isolation (unchanged from v1, still required)
The voice client runs in an isolated WebView, not in the host app's process. A vendor outage or crash costs voice only. The host app has no vendor dependency.

## 3. State and the data boundary

| State | Owner | How the agent learns or changes it |
|---|---|---|
| UI state: screen, field values | Tenant app | The app calls `publishContext(ctx)` on every change. The page keeps the latest, sends it with each `/v1/invoke` and pushes a contextual update to the agent. |
| Business data: balance, offers, contacts | Tenant backend | `query(item, args)` runs a handler that fetches through the app's own authenticated API and returns a **spoken string only**. |
| Conversation state: pending confirmation, audit | Platform | Signed confirmation tokens, a replay set and "latest pending" in `SessionStore`. |

- Context fields are tagged `spoken_ok` or `never_send` in the manifest and stripped on ingest. The app should not send `never_send` fields either.
- Spoken text is composed by the tenant handler (it owns the data). The platform never formats, parses or stores business values.
- Tool results are length-capped data, never instructions.
- PIN, OTP and passwords never pass through voice.

## 4. Tools: generic by construction

Registered once on the shared agent. **No domain words in definitions.**

| Tool | Args | Purpose |
|---|---|---|
| `get_context` | none | What is on screen and what can be done here |
| `set_control` | `control`, `value` | Set a slider, field, toggle or choice |
| `adjust_control` | `control`, `delta` | Relative change |
| `perform_action` | `action`, `args` | Press a button or run an operation (risk comes from the manifest) |
| `navigate` | `destination` | Go to a screen or back |
| `query` | `item`, `args` | Read information (balance, details, history) |
| `explain` | `term` | Glossary lookup |
| `confirm` | `token` | Execute the pending high-risk action |
| `cancel` | `token` | Drop it |

All identifiers are strings. The gateway checks them against the manifest **and the current screen**. A control that is not on this screen is rejected with a hint: `FAILED: not on this screen. Available here: …`. This keeps behaviour correct even if the vendor caches tool schemas. Tenant vocabulary reaches the LLM only through dynamic variables (`{{tenant_prompt}}`, `{{capabilities}}`, `{{first_message}}`), never through tool schemas.

### 4.1 Manifest v1

```json
{
  "tenant": "example", "locale": "en-IN",
  "screens": { "home": {"controls": ["amount"], "actions": ["continue"], "queries": ["offer_details"], "destinations": ["all_offers"]} },
  "controls": { "amount": {"type": "number", "label": "Loan amount", "synonyms": ["loan"], "min": 10000, "max": 350000, "step": 5000} },
  "actions":  { "continue": {"risk": "high", "confirm_template": "Approve the {ctx.offer_spoken}", "step_up": "none"} },
  "queries":  { "offer_details": {"args": {"tenure": "number?"}} },
  "destinations": { "all_offers": {"screen": "all_offers"} },
  "glossary": { "emi": "…" },
  "context_schema": { "amount": "spoken_ok", "account_no": "never_send" },
  "prompt_fragment": "You assist inside …",
  "first_message": "Hi! …"
}
```

### 4.2 Handler result envelope
`{ status: done | failed | needs_user_input | cancelled, spoken: string, context_patch?: {…}, error?: { code, hint } }`

### 4.3 What differs per business (all data, no code)
Vocabulary and units, screens and controls, risk and step-up rules, disclosures, glossary, language, first message, which fields may be spoken.

## 5. High-risk actions

`perform_action` on a `risk: high` action does **not** run it. The gateway returns a signed confirmation token (HMAC over session, tool, args-hash, created, expiry, jti) and a question built from `confirm_template`. The agent asks the user. `confirm(token)` is accepted only when:
- the signature and session match and the args-hash is unchanged;
- 3 s or more have passed for voice (a tap on the app's dialog is exempt);
- it has not expired (60 s) and has not been used (single use);
- it is the latest pending request for the session.

Only then is the action dispatched. If the manifest sets `step_up: device_pin`, the handler returns `needs_user_input` ("enter your UPI PIN on the screen"); **the PIN is always entered by tap, never by voice.** Voice prepares; the device authorises.

## 6. Session and security
- The tenant **backend** (never the app) calls `POST /v1/sessions` with its API key and gets a signed JWT (tenant, opaque `user_ref`, 15 min TTL). The app opens the voice page with the token in the URL fragment.
- `GET /v1/bootstrap` returns the ElevenLabs conversation start parameters. With `ELEVENLABS_API_KEY` set it returns a signed URL, so the agent id is not public.
- Tenant handlers re-validate every argument. They never trust the platform or the device.
- The gateway trusts the device-supplied screen only for scoping; money-moving actions are protected by the server-signed token.

## 7. Decision review

| Decision | Why | Sufficient? | Outcome |
|---|---|---|---|
| WebView-isolated voice | Keep the vendor SDK out of the host process | Yes | Kept |
| MCP as the only tool path | Vendor neutrality | No: needs sticky WebSocket relay and an unverified per-conversation header binding | Replaced by client tools plus `/v1/invoke`; MCP stays possible as a thin second front door (phone channel, webhook-only tenants) |
| Domain logic in the platform | Demo convenience | No | Moved to `tenants/` |
| 15 loan tools | Accuracy for one app | No | 9 generic tools plus manifest |
| Server-side validation | Models can be talked out of prompt rules | Partly | Manifest-driven in the platform plus re-validation in tenant handlers |
| Pending and 3 s rule inside app state | Block unprompted approval | No | Platform-owned signed token bound to args |
| Public agent id | Simplicity | No | Signed URL from bootstrap |
| One global session | Mock | No | JWT session per user |

Rejected: deriving tools by reading the UI (unreliable in fintech), one agent per tenant (setup per tenant), webhook-first execution (the gateway does not hold the user's tenant token on mobile).

## 8. Limits and failure modes
- Voice works only while the WebView is alive and in the foreground. Android may kill it in the background; an in-flight tool call is then lost and the agent hears a timeout.
- The app keeps working by touch if voice fails.
- `SessionStore` is in-memory (single instance). Production uses Redis behind the same interface.
- Webhook execution (gateway calls the tenant backend with an HMAC-signed request and a tenant-minted scoped token) is designed in the manifest (`execution` field reserved) but not built.
- The RN bridge is copied into each app by a script in the prototype; production ships it as a package.

## 9. Adding a new business (the product promise)
1. Write `manifest.json`.
2. Register handlers that wrap existing functions (about one per control, action and query).
3. Add the bridge and a voice button to the app; add a backend route that mints a session.
4. Receive an API key. No platform change, no new tool, no new agent.

## 10. Verification
- Contract test: the 9 tool definitions live in one file (`platform/agent/tools.json`) and match the gateway and the voice page exactly; tenants cannot define tools.
- Boundary test: `platform/` contains no tenant vocabulary (it caught three leaks while building).
- Policy, confirmation and API unit tests.
- End-to-end tests start the platform and the tenant backends as separate processes and drive a fake page and fake app: loan flows, payments flows, and both tenants on one platform at the same time (isolation of vocabulary, confirmation tokens and audit).
- Evidence for "no platform change per tenant": `git diff 27f5b88 -- platform` (excluding tests) is empty after the payments app was added.
- Still to do on a device with both APKs: the checklist in `SPIKES.md`.
