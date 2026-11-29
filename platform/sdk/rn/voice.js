// Voice bridge for React Native hosts (~100 lines of logic, no vendor code, no network code).
// The voice page runs in an isolated WebView; this file only relays messages between it and the app.
//
//   <VoiceDock ref={dock} getVoiceUrl={...} onCall={router} context={ctx} onPending={...} onPendingClear={...} onClose={...} />
//
// The app keeps full control: handlers run the app's OWN functions with the user's OWN login.
import React, { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from "react";
import { Alert, Linking, PermissionsAndroid, Platform, Pressable, StyleSheet, Text, View } from "react-native";
import { WebView } from "react-native-webview";

// ---- result helpers: what a handler returns to the voice page ----
export const done = (spoken, context_patch) => ({ status: "done", spoken, context_patch });
export const failed = (spoken) => ({ status: "failed", spoken });
export const needsUser = (spoken) => ({ status: "needs_user_input", spoken });

// ---- route a call from the platform to the app's own handlers ----
// map = { controls: {id: ({value, requested}) => result}, actions: {id: (args) => result},
//         queries: {id: (args) => result}, destinations: {id: () => result} }
export function createRouter(map) {
  return async (call) => {
    const table = { set_control: map.controls, action: map.actions, query: map.queries, navigate: map.destinations }[call.kind];
    const fn = table && table[call.id];
    if (!fn) return failed("This app does not support that yet.");
    try {
      const r = await fn(call.args || {});
      return typeof r === "string" ? done(r) : r || done("Done.");
    } catch (e) {
      return failed("Something went wrong in the app: " + String((e && e.message) || e));
    }
  };
}

// ---- microphone permission (Android). Returns true when voice can start. ----
export async function requestMic() {
  if (Platform.OS !== "android") return true;
  const r = await PermissionsAndroid.request(PermissionsAndroid.PERMISSIONS.RECORD_AUDIO);
  if (r === PermissionsAndroid.RESULTS.GRANTED) return true;
  const blocked = r === PermissionsAndroid.RESULTS.NEVER_ASK_AGAIN;
  Alert.alert(
    "Microphone access needed",
    blocked
      ? "Microphone access is turned off for this app. Turn it on in Settings to talk to the assistant. You can still use the app by touch."
      : "The voice assistant needs the microphone to hear you. You can still use the app by touch.",
    blocked
      ? [{ text: "Not now", style: "cancel" }, { text: "Open settings", onPress: () => Linking.openSettings() }]
      : [{ text: "Not now", style: "cancel" }, { text: "Try again", onPress: () => requestMic() }]
  );
  return false;
}

// ---- the panel ----
export const VoiceDock = forwardRef(function VoiceDock(
  { getVoiceUrl, onCall, context, onPending, onPendingClear, onClose, title = "Voice assistant", height = 280, micStatus = "unknown", theme = {} },
  ref
) {
  const [url, setUrl] = useState(null);
  const [error, setError] = useState(null);
  const [reload, setReload] = useState(0);
  const web = useRef(null);
  const ready = useRef(false);
  const latest = useRef({ onCall, onPending, onPendingClear, context });
  latest.current = { onCall, onPending, onPendingClear, context };

  useEffect(() => {
    let alive = true;
    setUrl(null); setError(null); ready.current = false;
    getVoiceUrl().then((u) => alive && setUrl(u)).catch((e) => alive && setError(String((e && e.message) || e)));
    return () => { alive = false; };
  }, [reload]);

  const post = useCallback((msg) => {
    web.current?.injectJavaScript(`window.__voiceHost && window.__voiceHost(${JSON.stringify(msg)}); true;`);
  }, []);

  useEffect(() => { if (ready.current) post({ type: "context", context }); }, [JSON.stringify(context)]);

  useImperativeHandle(ref, () => ({
    confirm: (token) => post({ type: "confirm_tap", token }),
    cancel: (token) => post({ type: "cancel_tap", token }),
  }), [post]);

  const onMessage = async (e) => {
    let m;
    try { m = JSON.parse(e.nativeEvent.data); } catch { return; }
    const h = latest.current;
    if (m.type === "ready") { ready.current = true; post({ type: "context", context: h.context }); }
    else if (m.type === "call") post({ type: "result", id: m.id, result: await h.onCall(m.call) });
    else if (m.type === "pending") h.onPending && h.onPending(m);
    else if (m.type === "pending_clear") h.onPendingClear && h.onPendingClear();
  };

  const c = { bg: "#1c1c1e", text: "#fff", link: "#b57bff", muted: "#a9a9ae", ...theme };
  return (
    <View style={[st.box, { height, backgroundColor: c.bg }]}>
      <View style={st.head}>
        <Text style={[st.title, { color: c.text }]}>{title}</Text>
        <Pressable onPress={onClose} hitSlop={12}><Text style={[st.close, { color: c.link }]}>Close ✕</Text></Pressable>
      </View>
      {error ? (
        <Pressable style={st.fail} onPress={() => setReload((n) => n + 1)}>
          <Text style={{ color: c.muted, textAlign: "center", lineHeight: 21 }}>
            Voice is unavailable right now. The rest of the app still works.{"\n"}Tap to retry.
          </Text>
        </Pressable>
      ) : url ? (
        <WebView
          key={reload}
          ref={web}
          source={{ uri: url }}
          style={{ flex: 1, backgroundColor: c.bg }}
          javaScriptEnabled domStorageEnabled originWhitelist={["*"]}
          mediaPlaybackRequiresUserAction={false} allowsInlineMediaPlayback
          mediaCapturePermissionGrantType="grant"
          injectedJavaScriptBeforeContentLoaded={`window.__nativeMic = ${JSON.stringify(micStatus)}; true;`}
          onMessage={onMessage}
          onError={() => setError("webview")} onHttpError={() => setError("http")}
        />
      ) : (
        <View style={st.fail}><Text style={{ color: c.muted }}>Starting…</Text></View>
      )}
    </View>
  );
});

const st = StyleSheet.create({
  box: { borderTopWidth: 1, borderTopColor: "#3a3a3a" },
  head: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingHorizontal: 16, paddingTop: 10 },
  title: { fontSize: 15, fontWeight: "600" },
  close: { fontSize: 14, fontWeight: "600" },
  fail: { flex: 1, alignItems: "center", justifyContent: "center", padding: 20 },
});
