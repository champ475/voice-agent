import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  ActivityIndicator, Alert, AppState, BackHandler, Linking, Modal, PermissionsAndroid, Platform,
  Pressable, ScrollView, StatusBar, StyleSheet, Text, View, useWindowDimensions,
} from "react-native";
import Slider from "@react-native-community/slider";
import { WebView } from "react-native-webview";
import { SafeAreaProvider, useSafeAreaInsets } from "react-native-safe-area-context";
import { BACKEND_URL, WS_URL } from "./config";

// ---------- helpers ----------
const inr = (n) => {
  const s = String(Math.abs(Math.round(n)));
  if (s.length <= 3) return "₹" + s;
  let head = s.slice(0, -3), out = [];
  while (head.length > 2) { out.unshift(head.slice(-2)); head = head.slice(0, -2); }
  if (head) out.unshift(head);
  return "₹" + [...out, s.slice(-3)].join(",");
};

const C = {
  black: "#000", body: "#252525", card: "#080808", text: "#fff", muted: "#a9a9ae",
  purple: "#8a1ff0", lilac: "#b57bff", track: "#3b3b3b", green: "#2eb85c", blue: "#1d3dd0",
};

// ---------- backend connection: REST for touch actions, WebSocket for live state ----------
function useLoan() {
  const [state, setState] = useState(null);
  const [live, setLive] = useState(false);
  const [notice, setNotice] = useState(null);
  const [error, setError] = useState(null);
  const noticeTimer = useRef(null);

  const say = useCallback((msg) => {
    setNotice(msg);
    clearTimeout(noticeTimer.current);
    noticeTimer.current = setTimeout(() => setNotice(null), 3500);
  }, []);

  const call = useCallback(async (path, body) => {
    try {
      const r = await fetch(BACKEND_URL + path, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}),
      });
      const j = await r.json();
      if (j.state) setState(j.state);
      if (j.ok === false) say(j.message);
    } catch (e) { say("Can't reach the server. Check your connection."); }
  }, [say]);

  const refresh = useCallback(async () => {
    try {
      const r = await fetch(BACKEND_URL + "/api/state");
      if (!r.ok) throw new Error("Server answered HTTP " + r.status);
      setState(await r.json());
      setError(null);
    } catch (e) { setError(String((e && e.message) || e)); }
  }, []);

  useEffect(() => {
    let ws, closed = false, retry = 0, timer;
    const connect = () => {
      ws = new WebSocket(WS_URL);
      ws.onopen = () => { retry = 0; setLive(true); };
      ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.type === "state") setState(m.state); };
      ws.onclose = () => { setLive(false); if (!closed) timer = setTimeout(connect, Math.min(5000, 1000 * ++retry)); };
      ws.onerror = () => ws.close();
    };
    connect();
    refresh();
    const sub = AppState.addEventListener("change", (st) => { if (st === "active") refresh(); });
    const poll = setInterval(refresh, 5000);   // keeps retrying while the server wakes up
    return () => { closed = true; clearTimeout(timer); clearInterval(poll); ws && ws.close(); sub.remove(); };
  }, [refresh]);

  return { state, live, notice, error, call };
}

// ---------- small components ----------
function RoundBtn({ label, onPress }) {
  return (
    <Pressable onPress={onPress} style={s.roundBtn} accessibilityLabel={label === "−" ? "Decrease amount" : "Increase amount"}>
      <Text style={s.roundBtnText}>{label}</Text>
    </Pressable>
  );
}

function Radio({ on }) {
  return (
    <View style={[s.radio, on && { borderColor: C.green }]}>
      {on && <View style={s.radioDot} />}
    </View>
  );
}

function OfferCard({ offer, selected, onSelect, onDetails }) {
  return (
    <Pressable onPress={onSelect} style={s.card}>
      {offer.recommended && (
        <View style={s.tag}><Text style={s.tagText}>Recommended</Text></View>
      )}
      <View style={[s.cardRow, offer.recommended && { paddingTop: 34 }]}>
        <View style={s.logo}>
          <Text style={s.logoMark}>❦</Text>
          <Text style={s.logoText}>Piramal{"\n"}Finance</Text>
        </View>
        <View style={{ flex: 1, marginLeft: 12, minWidth: 0 }}>
          <Text style={s.tenure} numberOfLines={1} adjustsFontSizeToFit maxFontSizeMultiplier={1.1}>{offer.tenure} months</Text>
          <Text style={s.rate} numberOfLines={1} adjustsFontSizeToFit maxFontSizeMultiplier={1.1}>{offer.rate}% per month</Text>
          <Pressable onPress={onDetails} hitSlop={8}>
            <Text style={s.link} numberOfLines={1} maxFontSizeMultiplier={1.1}>View details</Text>
          </Pressable>
        </View>
        <View style={{ alignItems: "flex-end", marginRight: 10 }}>
          <Text style={s.emi} numberOfLines={1} maxFontSizeMultiplier={1.1}>{inr(offer.emi)}</Text>
          <Text style={s.rate} numberOfLines={1} maxFontSizeMultiplier={1.1}>per month</Text>
        </View>
        <Radio on={selected} />
      </View>
    </Pressable>
  );
}

function Overlay({ title, onBack, children }) {
  return (
    <View style={s.overlay}>
      <View style={s.overlayHead}>
        <Pressable onPress={onBack} hitSlop={12}><Text style={s.back}>←</Text></Pressable>
        <Text style={s.overlayTitle}>{title}</Text>
      </View>
      <ScrollView contentContainerStyle={{ padding: 20, paddingBottom: 24 }}>{children}</ScrollView>
    </View>
  );
}

function DetailsView({ state, call }) {
  const o = state.offers.find((x) => x.tenure === state.details_tenure);
  if (!o) return null;
  const rows = [
    ["Lender", o.lender],
    ["Loan amount", inr(state.amount)],
    ["Tenure", `${o.tenure} months`],
    ["Interest rate", `${o.rate}% per month`],
    ["Monthly EMI", inr(o.emi)],
    ["Total interest", inr(o.total_interest)],
    ["Total payable", inr(o.total_payable)],
    ["Processing fee (2%)", inr(o.processing_fee)],
  ];
  return (
    <Overlay title={`${o.tenure} month offer`} onBack={() => call("/api/back")}>
      <View style={s.detailsCard}>
        {rows.map(([k, v], i) => (
          <View key={k} style={[s.detailRow, i === rows.length - 1 && { borderBottomWidth: 0 }]}>
            <Text style={s.detailKey}>{k}</Text>
            <Text style={s.detailVal}>{v}</Text>
          </View>
        ))}
      </View>
      <Text style={s.fine}>Sample figures for this demo only.</Text>
      {state.selected !== o.tenure && (
        <Pressable style={s.secondaryBtn} onPress={() => call("/api/select", { tenure: o.tenure })}>
          <Text style={s.secondaryText}>Select this offer</Text>
        </Pressable>
      )}
    </Overlay>
  );
}

function AllOffersView({ state, call }) {
  return (
    <Overlay title="All offers" onBack={() => call("/api/back")}>
      {state.offers.map((o) => (
        <OfferCard key={o.tenure} offer={{ ...o, recommended: false }} selected={state.selected === o.tenure}
          onSelect={() => call("/api/select", { tenure: o.tenure })}
          onDetails={() => call("/api/details", { tenure: o.tenure })} />
      ))}
    </Overlay>
  );
}

function ResultView({ state, call }) {
  const ok = state.screen === "approved";
  const o = state.offers.find((x) => x.tenure === state.selected);
  return (
    <View style={s.result}>
      <Text style={[s.resultIcon, { color: ok ? C.green : C.muted }]}>{ok ? "✓" : "×"}</Text>
      <Text style={s.resultTitle}>{ok ? "Offer approved" : "Application closed"}</Text>
      <Text style={s.resultSub}>
        {ok ? `${o.tenure} months · ${inr(state.amount)} · EMI ${inr(o.emi)}\nDemo only. Nothing was submitted.` : "You left the loan application. Your amount and offer are saved."}
      </Text>
      <Pressable style={[s.continue, { marginTop: 28, alignSelf: "stretch" }]} onPress={() => call("/api/reopen")}>
        <Text style={s.continueText}>{ok ? "Back to offers" : "Resume application"}</Text>
      </Pressable>
      <Pressable style={[s.secondaryBtn, { alignSelf: "stretch" }]} onPress={() => call("/api/reset")}>
        <Text style={s.secondaryText}>Start over</Text>
      </Pressable>
    </View>
  );
}

function ConfirmDialog({ pending, call }) {
  return (
    <Modal transparent visible={!!pending} animationType="fade" onRequestClose={() => call("/api/cancel")}>
      <View style={s.scrim}>
        <View style={s.dialog}>
          <Text style={s.dialogTitle}>Please confirm</Text>
          <Text style={s.dialogBody}>{pending?.summary}.</Text>
          <Text style={s.dialogHint}>You can tap a button or say “yes” or “no”.</Text>
          <View style={{ flexDirection: "row", gap: 12, marginTop: 18 }}>
            <Pressable style={[s.dialogBtn, { backgroundColor: "#3b3b3b" }]} onPress={() => call("/api/cancel")}>
              <Text style={s.continueText}>Cancel</Text>
            </Pressable>
            <Pressable style={[s.dialogBtn, { backgroundColor: C.purple }]} onPress={() => call("/api/confirm")}>
              <Text style={s.continueText}>Confirm</Text>
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );
}

function VoicePanel({ onClose, activity, micStatus }) {
  const [reload, setReload] = useState(0);
  const [failed, setFailed] = useState(false);
  const { height } = useWindowDimensions();
  // about a third of the screen, so the offers stay visible while talking
  const panelHeight = Math.min(300, Math.max(230, Math.round(height * 0.33)));
  return (
    <View style={[s.voice, { height: panelHeight }]}>
      <View style={s.voiceHead}>
        <Text style={s.voiceTitle}>Voice assistant</Text>
        <View style={{ flexDirection: "row", gap: 18 }}>
          {/* Fallback: the same voice page in the phone's browser. State still syncs live to this screen. */}
          <Pressable onPress={() => Linking.openURL(BACKEND_URL + "/voice")} hitSlop={12}>
            <Text style={s.voiceClose}>Open in browser ↗</Text>
          </Pressable>
          <Pressable onPress={onClose} hitSlop={12}><Text style={s.voiceClose}>Close ✕</Text></Pressable>
        </View>
      </View>
      {activity?.length > 0 && (
        <View style={s.activity}>
          {activity.slice(0, 2).map((a, i) => (
            <Text key={a.ts + a.action + i} numberOfLines={1} style={s.activityText}>
              {a.source === "voice" ? "🎙" : "👆"} {a.action} · {a.detail}
            </Text>
          ))}
        </View>
      )}
      {failed ? (
        <Pressable style={s.voiceFail} onPress={() => { setFailed(false); setReload((n) => n + 1); }}>
          <Text style={s.voiceFailText}>Voice is unavailable right now. The rest of the app still works.{"\n"}Tap to retry.</Text>
        </Pressable>
      ) : (
        <WebView
          key={reload}
          source={{ uri: BACKEND_URL + "/voice" }}
          style={{ flex: 1, backgroundColor: "#1c1c1e" }}
          javaScriptEnabled domStorageEnabled originWhitelist={["*"]}
          mediaPlaybackRequiresUserAction={false} allowsInlineMediaPlayback
          mediaCapturePermissionGrantType="grant"
          injectedJavaScriptBeforeContentLoaded={`window.__nativeMic = ${JSON.stringify(micStatus || "unknown")}; true;`}
          onError={() => setFailed(true)} onHttpError={() => setFailed(true)}
        />
      )}
    </View>
  );
}

// ---------- main screen ----------
function Main() {
  const insets = useSafeAreaInsets();
  const { state, live, notice, error, call } = useLoan();
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [micStatus, setMicStatus] = useState("unknown");
  const [sliderValue, setSliderValue] = useState(null);

  useEffect(() => { if (state) setSliderValue(state.amount); }, [state?.amount]);

  useEffect(() => {
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (state && (state.screen === "details" || state.screen === "all_offers")) { call("/api/back"); return true; }
      if (voiceOpen) { setVoiceOpen(false); return true; }
      if (state && state.screen === "approved") { call("/api/reopen"); return true; }
      return false;
    });
    return () => sub.remove();
  }, [state?.screen, voiceOpen, call]);

  const openVoice = async function openVoice() {
    if (Platform.OS === "android") {
      const r = await PermissionsAndroid.request(PermissionsAndroid.PERMISSIONS.RECORD_AUDIO);
      setMicStatus(r);
      if (r !== PermissionsAndroid.RESULTS.GRANTED) {
        const blocked = r === PermissionsAndroid.RESULTS.NEVER_ASK_AGAIN;
        Alert.alert(
          "Microphone access needed",
          blocked
            ? "Microphone access is turned off for this app. Turn it on in Settings to talk to the assistant. You can still use the app by touch."
            : "The voice assistant needs the microphone to hear you. You can still use the app by touch.",
          blocked
            ? [{ text: "Not now", style: "cancel" }, { text: "Open settings", onPress: () => Linking.openSettings() }]
            : [{ text: "Not now", style: "cancel" }, { text: "Try again", onPress: () => openVoice() }],
        );
        return;
      }
    }
    setVoiceOpen(true);
  };

  if (!state) {
    return (
      <View style={[s.root, { alignItems: "center", justifyContent: "center", backgroundColor: C.black }]}>
        <ActivityIndicator color={C.lilac} size="large" />
        <Text style={s.waking}>Connecting to the server…{"\n"}The first start can take up to a minute.</Text>
        <Text style={s.wakingUrl}>{BACKEND_URL}</Text>
        {BACKEND_URL.includes("YOUR-APP") && (
          <Text style={s.wakingErr}>config.js still has the placeholder URL. Set BACKEND_URL to your deployed server, save, then reload the app.</Text>
        )}
        {error && <Text style={s.wakingErr}>Last error: {error}</Text>}
      </View>
    );
  }

  const closed = state.screen === "approved" || state.screen === "exited";
  const cards = state.visible.map((t) => state.offers.find((o) => o.tenure === t));

  return (
    <View style={s.root}>
      <StatusBar barStyle="light-content" backgroundColor="transparent" translucent />

      {closed ? (
        <View style={{ flex: 1, paddingTop: insets.top }}><ResultView state={state} call={call} /></View>
      ) : (
        <>
          {/* header: amount + slider */}
          <View style={[s.header, { paddingTop: insets.top + 12 }]}>
            <View style={s.headerTop}>
              <Pressable hitSlop={12} onPress={() => call("/api/request/exit")} accessibilityLabel="Exit"><Text style={s.back}>←</Text></Pressable>
              <Text style={[s.live, { color: live ? C.green : C.muted }]}>● {live ? "Live" : "Reconnecting"}</Text>
              <Pressable style={s.help} onPress={openVoice} accessibilityLabel="Help"><Text style={s.helpText}>?</Text></Pressable>
            </View>
            <Text style={s.label}>Loan amount</Text>
            <View style={s.amountRow}>
              <RoundBtn label="−" onPress={() => call("/api/adjust", { change: -state.step })} />
              <Text style={s.amount} adjustsFontSizeToFit numberOfLines={1}>{inr(sliderValue ?? state.amount)}</Text>
              <RoundBtn label="+" onPress={() => call("/api/adjust", { change: state.step })} />
            </View>
            <Slider
              style={{ marginTop: 18, height: 40 }}
              minimumValue={state.min} maximumValue={state.max} step={state.step} value={sliderValue ?? state.amount}
              minimumTrackTintColor={C.lilac} maximumTrackTintColor={C.track} thumbTintColor="#fff"
              onValueChange={setSliderValue}
              onSlidingComplete={(v) => call("/api/amount", { amount: v })}
            />
            <View style={s.minmax}>
              <Text style={s.minmaxText}>{inr(state.min)}</Text>
              <Text style={s.minmaxText}>{inr(state.max)}</Text>
            </View>
          </View>

          {/* offers */}
          <View style={{ flex: 1 }}>
            <ScrollView contentContainerStyle={{ padding: 20, paddingBottom: 24 }}>
              <View style={s.sectionRow}>
                <Text style={s.section}>BEST OFFERS FOR YOU</Text>
                <Pressable onPress={() => call("/api/all-offers")} hitSlop={8}><Text style={s.viewAll}>View all offers</Text></Pressable>
              </View>
              {cards.map((o) => (
                <OfferCard key={o.tenure} offer={o} selected={state.selected === o.tenure}
                  onSelect={() => call("/api/select", { tenure: o.tenure })}
                  onDetails={() => call("/api/details", { tenure: o.tenure })} />
              ))}
              <Text style={s.terms}>
                By continuing, you agree to our <Text style={{ color: C.lilac }}>Terms & Conditions</Text> and authorize us to contact/call you regarding loan assistance
              </Text>
            </ScrollView>

            {state.screen === "details" && <DetailsView state={state} call={call} />}
            {state.screen === "all_offers" && <AllOffersView state={state} call={call} />}

            {notice && <View style={s.notice}><Text style={s.noticeText}>{notice}</Text></View>}
          </View>
        </>
      )}

      {voiceOpen && <VoicePanel onClose={() => setVoiceOpen(false)} activity={state.activity} micStatus={micStatus} />}

      {!closed && (
        <View style={[s.bottom, { paddingBottom: Math.max(insets.bottom, 12) }]}>
          <View style={{ flexDirection: "row", gap: 12 }}>
            {!voiceOpen && (
              <Pressable style={s.askBtn} onPress={openVoice} accessibilityLabel="Talk to assistant">
                <Text style={{ fontSize: 20 }}>🎤</Text>
                <Text style={s.askText} maxFontSizeMultiplier={1.1}>Ask</Text>
              </Pressable>
            )}
            <Pressable style={[s.continue, { flex: 1 }]} onPress={() => call("/api/request/continue")}>
              <Text style={s.continueText}>Continue</Text>
            </Pressable>
          </View>
        </View>
      )}

      <ConfirmDialog pending={state.pending} call={call} />
    </View>
  );
}

export default function App() {
  return <SafeAreaProvider><Main /></SafeAreaProvider>;
}

// ---------- styles ----------
const s = StyleSheet.create({
  root: { flex: 1, backgroundColor: C.body },
  waking: { color: C.muted, textAlign: "center", marginTop: 18, lineHeight: 22 },
  wakingUrl: { color: "#6f6f76", textAlign: "center", marginTop: 14, fontSize: 12, paddingHorizontal: 24 },
  wakingErr: { color: "#ff9d9d", textAlign: "center", marginTop: 10, fontSize: 13, lineHeight: 19, paddingHorizontal: 24 },

  header: { backgroundColor: C.black, paddingHorizontal: 20, paddingBottom: 14 },
  headerTop: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  back: { color: C.text, fontSize: 30 },
  live: { fontSize: 12 },
  help: { width: 38, height: 38, borderRadius: 19, borderWidth: 2, borderColor: C.text, alignItems: "center", justifyContent: "center" },
  helpText: { color: C.text, fontSize: 20, fontWeight: "600" },
  label: { color: "#d6d6da", fontSize: 18, textAlign: "center", marginTop: 4 },
  amountRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", marginTop: 8 },
  amount: { color: C.text, fontSize: 48, fontWeight: "700", flex: 1, textAlign: "center" },
  roundBtn: { width: 54, height: 54, borderRadius: 27, backgroundColor: "#35124f", alignItems: "center", justifyContent: "center" },
  roundBtnText: { color: C.lilac, fontSize: 32, lineHeight: 36 },
  minmax: { flexDirection: "row", justifyContent: "space-between" },
  minmaxText: { color: "#c9c9ce", fontSize: 15 },

  sectionRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 18, marginTop: 4 },
  section: { color: "#c9c9ce", fontSize: 14, letterSpacing: 1.6 },
  viewAll: { color: C.lilac, fontSize: 15, fontWeight: "600" },

  card: { backgroundColor: C.card, borderRadius: 20, marginBottom: 14, overflow: "hidden" },
  tag: { position: "absolute", top: 0, left: 0, backgroundColor: C.blue, paddingHorizontal: 16, paddingVertical: 5, borderBottomRightRadius: 16 },
  tagText: { color: "#0a1250", fontSize: 12, fontWeight: "600" },
  cardRow: { flexDirection: "row", alignItems: "center", padding: 14 },
  logo: { width: 56, height: 56, borderRadius: 14, backgroundColor: "#fff", alignItems: "center", justifyContent: "center" },
  logoMark: { color: "#d4472b", fontSize: 18, lineHeight: 20 },
  logoText: { color: "#222", fontSize: 9, fontWeight: "700", textAlign: "center", lineHeight: 10 },
  tenure: { color: C.text, fontSize: 20, fontWeight: "700" },
  rate: { color: C.muted, fontSize: 13, marginTop: 2 },
  link: { color: "#d6d6da", fontSize: 13, fontWeight: "600", textDecorationLine: "underline", marginTop: 6 },
  emi: { color: C.text, fontSize: 19, fontWeight: "600" },
  radio: { width: 30, height: 30, borderRadius: 15, borderWidth: 2.5, borderColor: C.text, alignItems: "center", justifyContent: "center" },
  radioDot: { width: 16, height: 16, borderRadius: 8, backgroundColor: C.green },
  terms: { color: C.muted, fontSize: 12, textAlign: "center", lineHeight: 17, marginTop: 8, paddingHorizontal: 8 },

  bottom: { backgroundColor: C.body, borderTopWidth: 1, borderTopColor: "#3a3a3a", paddingHorizontal: 20, paddingTop: 12 },
  continue: { backgroundColor: C.purple, borderRadius: 14, height: 56, alignItems: "center", justifyContent: "center" },
  continueText: { color: "#fff", fontSize: 18, fontWeight: "600" },

  overlay: { ...StyleSheet.absoluteFillObject, backgroundColor: C.body },
  overlayHead: { flexDirection: "row", alignItems: "center", gap: 14, paddingHorizontal: 20, paddingTop: 14 },
  overlayTitle: { color: C.text, fontSize: 20, fontWeight: "600" },
  detailsCard: { backgroundColor: C.card, borderRadius: 20, paddingHorizontal: 18 },
  detailRow: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: "#262626" },
  detailKey: { color: C.muted, fontSize: 15 },
  detailVal: { color: C.text, fontSize: 15, fontWeight: "600" },
  fine: { color: C.muted, fontSize: 12, marginTop: 12, textAlign: "center" },
  secondaryBtn: { marginTop: 18, borderRadius: 14, height: 50, borderWidth: 1.5, borderColor: C.lilac, alignItems: "center", justifyContent: "center" },
  secondaryText: { color: C.lilac, fontSize: 16, fontWeight: "600" },

  askBtn: { backgroundColor: "#35124f", borderRadius: 14, height: 56, paddingHorizontal: 18, flexDirection: "row", alignItems: "center", gap: 8 },
  askText: { color: C.lilac, fontSize: 17, fontWeight: "600" },
  notice: { position: "absolute", left: 16, right: 16, top: 8, backgroundColor: "#4a1d1d", borderRadius: 12, padding: 12 },
  noticeText: { color: "#ffd9d9", fontSize: 13, lineHeight: 18 },

  voice: { backgroundColor: "#1c1c1e", borderTopWidth: 1, borderTopColor: "#3a3a3a" },
  voiceHead: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingHorizontal: 16, paddingTop: 10 },
  voiceTitle: { color: C.text, fontSize: 15, fontWeight: "600" },
  voiceClose: { color: C.lilac, fontSize: 14, fontWeight: "600" },
  activity: { paddingHorizontal: 16, paddingTop: 6, gap: 2 },
  activityText: { color: C.muted, fontSize: 12 },
  voiceFail: { flex: 1, alignItems: "center", justifyContent: "center", padding: 20 },
  voiceFailText: { color: C.muted, textAlign: "center", lineHeight: 21 },

  scrim: { flex: 1, backgroundColor: "rgba(0,0,0,0.7)", justifyContent: "center", padding: 24 },
  dialog: { backgroundColor: "#1c1c1e", borderRadius: 20, padding: 22 },
  dialogTitle: { color: C.text, fontSize: 20, fontWeight: "700" },
  dialogBody: { color: "#e4e4e8", fontSize: 16, lineHeight: 23, marginTop: 10 },
  dialogHint: { color: C.muted, fontSize: 13, marginTop: 10 },
  dialogBtn: { flex: 1, height: 50, borderRadius: 12, alignItems: "center", justifyContent: "center" },

  result: { flex: 1, alignItems: "center", justifyContent: "center", padding: 28 },
  resultIcon: { fontSize: 72, fontWeight: "300" },
  resultTitle: { color: C.text, fontSize: 26, fontWeight: "700", marginTop: 6 },
  resultSub: { color: C.muted, fontSize: 15, textAlign: "center", lineHeight: 23, marginTop: 10 },
});
