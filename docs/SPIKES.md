# Phase 1: vendor assumptions and safe defaults

These ElevenLabs behaviours were checked against the documentation only. They could not be run in the build session (no API key, no device). The design uses a safe default for each, so nothing below blocks the build. Verify them on the first device test and tick the boxes.

| # | Assumption | Safe default used in the build | If the assumption is false | Verified |
|---|---|---|---|---|
| S1 | Client tool parameters accept free-form objects | Every parameter is a **string**. Structured arguments travel as one JSON string in `args`. | Nothing to change | [ ] |
| S2 | Dynamic variables (`{{tenant_prompt}}`, `{{capabilities}}`, `{{first_message}}`) fill the agent prompt per conversation without enabling overrides | The agent can always call `get_context`, which returns the screen's capabilities from the manifest. | Agent learns capabilities from `get_context` only (one extra tool call at the start) | [ ] |
| S3 | `conversation.sendContextualUpdate(text)` exists in `@elevenlabs/client` | The call is wrapped in try/catch and optional. | Agent reads screen state with `get_context` (already the rule in the base prompt) | [ ] |
| S4 | A signed URL can start a private agent | `/v1/bootstrap` returns `agent_id` by default and a signed URL only when `ELEVENLABS_API_KEY` is set. | Keep the public agent id (prototype) | [ ] |
| S5 | A client-tool call round-trips inside the Android WebView, and a slow handler times out gracefully | The page enforces its own 8 s host timeout and returns a spoken failure. | Switch the page to the WebSocket connection type or open the voice page in the browser (fallback already in the app) | [ ] |

## How to verify (about 15 minutes, on the first build)
1. Create the 9 client tools in the agent as described in `platform/agent/agent_setup.md`. Tick S1 if saving works with all-string parameters.
2. Paste the base prompt. Start a test conversation from the dashboard with dynamic variables set. Tick S2 if the placeholders are replaced in the conversation log.
3. Open the voice page in the app. Check the page log for `contextual update sent` (S3) and for the tool call result (S5).
4. Set `ELEVENLABS_API_KEY` on the platform and restart. Tick S4 if the page connects through the signed URL.
