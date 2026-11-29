# Host SDK (React Native)

`rn/voice.js` is the only code a host app adds for voice. It has no vendor code and no network code; it relays messages between the isolated voice WebView and the app's own handlers.

```js
import { VoiceDock, createRouter, requestMic, done, failed, needsUser } from "./voice";

const router = createRouter({
  controls:     { level: ({ value }) => api.setLevel(value).then(r => done(r.spoken)) },
  actions:      { start: () => api.startJob().then(r => done(r.spoken)) },
  queries:      { status: () => api.status().then(r => done(r.spoken)) },
  destinations: { settings: () => { goTo("settings"); return done("Opened settings."); } },
});

<VoiceDock ref={dock} getVoiceUrl={fetchMyBackendVoiceUrl} onCall={router} context={ctx}
           onPending={(p) => showConfirm(p)} onPendingClear={hideConfirm} onClose={...} />
// dock.current.confirm(token) / .cancel(token) when the user taps your own dialog
```

Rules for handlers
- Run the app's own function with the user's own session. Never accept an argument you have not re-validated.
- Return `done(spoken)`, `failed(spoken)` or `needsUser(spoken)` (for a PIN or other tap-only step). `spoken` is read aloud, so keep it short and put amounts in words.
- Never put PINs, OTPs or passwords in `spoken` or in `context`.

Context (`ctx`) is `{ screen, values: {id: value}, display: {key: "spoken text"} }`. Only the fields listed as `spoken_ok` in your manifest reach the platform.

Prototype note: the file is copied into each app by `sync.sh`. In production it ships as a package.
