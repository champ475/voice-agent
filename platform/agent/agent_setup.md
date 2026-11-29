# Shared agent setup (once, for every tenant)

One ElevenLabs agent serves all apps. Nothing here changes when a new business is added.

## 1. Create the agent
Agents -> **Create agent** -> blank.

| Setting | Value |
|---|---|
| LLM | A fast, small model |
| Voice, language | Your choice |
| First message | `{{first_message}}` |
| Max conversation duration | 5 minutes |
| Authentication | Off for the prototype (public agent id). Turn it on and set `ELEVENLABS_API_KEY` on the gateway to use signed URLs. |

## 2. System prompt
Paste `base_prompt.md` as-is. The `{{...}}` placeholders are dynamic variables that the voice page fills per conversation from the tenant's manifest. If the dashboard asks you to declare them, add: `tenant_name`, `tenant_prompt`, `capabilities`, `first_message` (give each a placeholder default such as `the app`).

## 3. Add the 9 client tools
Agent -> Tools -> **Add tool** -> type **Client**. For each tool in `tools.json`:
- Name and description exactly as in `tools.json`.
- **Wait for response: on** (the agent must read the result).
- Parameters: every parameter is type **string**, with the description from `tools.json`. Required for the ones listed; `args` and `token` (on cancel) are optional.

| Tool | Parameters |
|---|---|
| `get_context` | none |
| `set_control` | `control`, `value` |
| `adjust_control` | `control`, `delta` |
| `perform_action` | `action`, `args` (optional) |
| `navigate` | `destination` |
| `query` | `item`, `args` (optional) |
| `explain` | `term` |
| `confirm` | `token` |
| `cancel` | `token` (optional) |

The platform exposes the same list at `GET /v1/tools`, and a test keeps `tools.json`, the gateway and the voice page identical.

## 4. Copy the agent id
Set it on the gateway as `ELEVENLABS_AGENT_ID`.

## 5. Check (also verifies the assumptions in `docs/SPIKES.md`)
1. Open a tenant app, tap the voice button, say "what can I do here?". The log should show a `get_context` call.
2. In the conversation log, confirm the prompt placeholders were replaced.
3. Ask for a sensitive action: the agent must ask first, then confirm only after your yes.
