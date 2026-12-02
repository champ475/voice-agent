// PayDemo: a UPI-payments look-alike (mock data, no real money). It uses the SAME voice SDK and the SAME 9 platform
// tools as the loan app. Everything voice-related here is: a manifest (../backend/manifest.json), the handlers in `router`
// below, and the published `context`. Nothing in the voice platform was changed for this app.
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ActivityIndicator, BackHandler, Modal, Pressable, ScrollView, StatusBar, StyleSheet, Text, TextInput, View, useWindowDimensions,
} from "react-native";
import { SafeAreaProvider, useSafeAreaInsets } from "react-native-safe-area-context";
import { BACKEND_URL } from "./config";
import { VoiceDock, createRouter, requestMic, done, failed, needsUser } from "./src/voice";

const C = { navy: "#012b72", cyan: "#00baf2", bg: "#f3f6fb", card: "#ffffff", text: "#1b2733", muted: "#6b7a8c", line: "#e4e9f0", green: "#21a366", red: "#d64545" };

const inr = (n) => {
  const s = String(Math.abs(Math.round(n)));
  if (s.length <= 3) return "₹" + s;
  let head = s.slice(0, -3), out = [];
  while (head.length > 2) { out.unshift(head.slice(-2)); head = head.slice(0, -2); }
  if (head) out.unshift(head);
  return "₹" + [...out, s.slice(-3)].join(",");
};
const rupees = (n) => Number(n).toLocaleString("en-IN") + " rupees";

// ---------- this app's own backend ----------
// A request can hang on a stale mobile connection. Abort it after `ms` and, for safe (idempotent)
// requests only, retry once on a fresh connection. Must stay well under the voice page's 20 s limit.
const fetchT = async (url, opts, ms) => {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), ms);
  try { return await fetch(url, { ...opts, signal: ctl.signal }); } finally { clearTimeout(t); }
};
const withRetry = async (fn, retry) => {
  try { return await fn(); } catch (e) { if (!retry) throw e; return fn(); }
};
const get = (p) => withRetry(async () => {
  const r = await fetchT(BACKEND_URL + p, undefined, 6000);
  if (!r.ok) throw new Error("Server answered HTTP " + r.status + " for " + p + " (check BACKEND_URL in config.js)");
  return r.json();
}, true);
// retry only for read-only calls such as /api/resolve; never for calls that move money or change state
const post = (p, b, retry = false) => withRetry(async () =>
  (await fetchT(BACKEND_URL + p, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b || {}) }, 8000)).json(), retry);

// ---------- small pieces ----------
function Tile({ icon, label, onPress }) {
  return (
    <Pressable style={s.tile} onPress={onPress} accessibilityLabel={label}>
      <View style={s.tileIcon}><Text style={{ fontSize: 24 }}>{icon}</Text></View>
      <Text style={s.tileLabel} numberOfLines={2}>{label}</Text>
    </Pressable>
  );
}

function TopBar({ title, onBack }) {
  const insets = useSafeAreaInsets();
  return (
    <View style={[s.topBar, { paddingTop: insets.top + 10 }]}>
      <Pressable onPress={onBack} hitSlop={12}><Text style={s.topBack}>←</Text></Pressable>
      <Text style={s.topTitle}>{title}</Text>
    </View>
  );
}

function TxnRow({ t }) {
  return (
    <View style={s.txn}>
      <View style={s.avatar}><Text style={s.avatarText}>{t.to[0]}</Text></View>
      <View style={{ flex: 1 }}>
        <Text style={s.txnName}>Paid to {t.to}</Text>
        <Text style={s.muted}>{t.ts}{t.note ? " · " + t.note : ""}</Text>
      </View>
      <Text style={s.txnAmt}>- {inr(t.amount)}</Text>
    </View>
  );
}

// ---------- screens ----------
function HomeScreen({ home, go, askVoice, openBalance, hideBalance, notice }) {
  const insets = useSafeAreaInsets();
  return (
    <ScrollView style={{ flex: 1 }} contentContainerStyle={{ paddingBottom: 20 }}>
      <View style={[s.hero, { paddingTop: insets.top + 12 }]}>
        <View style={s.heroTop}>
          <View style={s.avatarBig}><Text style={s.avatarBigText}>D</Text></View>
          <View style={{ flex: 1, marginLeft: 12 }}>
            <Text style={s.heroName}>Pay<Text style={{ color: C.cyan }}>Demo</Text></Text>
            <Text style={s.heroSub}>Hi, {home.user.name}</Text>
          </View>
          <Pressable style={s.ask} onPress={askVoice} accessibilityLabel="Talk to assistant"><Text style={s.askText}>🎤 Ask</Text></Pressable>
        </View>
        <View style={s.balanceCard}>
          <Text style={s.muted}>UPI balance · {home.user.bank} ••{home.user.account_tail}</Text>
          {home.balance_visible ? (
            <View style={s.balanceRow}>
              <Text style={s.balance}>{inr(home.balance)}</Text>
              <Pressable onPress={hideBalance} hitSlop={10}><Text style={s.link}>Hide</Text></Pressable>
            </View>
          ) : (
            <Pressable onPress={openBalance} style={s.balanceRow}>
              <Text style={s.balanceHidden}>₹ ••••••</Text>
              <Text style={s.link}>Check balance</Text>
            </Pressable>
          )}
        </View>
      </View>

      <Text style={s.section}>UPI Money Transfer</Text>
      <View style={s.tileRow}>
        <Tile icon="📷" label="Scan any QR" onPress={() => go("qr")} />
        <Tile icon="📱" label="To Mobile Number" onPress={() => go("send")} />
        <Tile icon="🏦" label="To Bank / UPI ID" onPress={() => notice("Not part of this demo")} />
        <Tile icon="💰" label="Check Balance" onPress={openBalance} />
      </View>

      <Text style={s.section}>Recharge & Bills</Text>
      <View style={s.tileRow}>
        <Tile icon="📶" label="Mobile Recharge" onPress={() => notice("Not part of this demo")} />
        <Tile icon="💡" label="Electricity" onPress={() => notice("Not part of this demo")} />
        <Tile icon="📺" label="DTH" onPress={() => notice("Not part of this demo")} />
        <Tile icon="🚗" label="FASTag" onPress={() => notice("Not part of this demo")} />
      </View>

      <View style={s.sectionRow}>
        <Text style={s.section}>Recent payments</Text>
        <Pressable onPress={() => go("history")} hitSlop={8}><Text style={s.link}>See all</Text></Pressable>
      </View>
      <View style={s.card}>{home.recent.map((t) => <TxnRow key={t.id} t={t} />)}</View>
      <Text style={s.fine}>Demo only. No real payments or bank access.</Text>
    </ScrollView>
  );
}

function QrScreen({ go, back }) {
  return (
    <View style={{ flex: 1, backgroundColor: "#0b0f14" }}>
      <TopBar title="Scan any QR" onBack={back} />
      <View style={s.qrBody}>
        <View style={s.qrFrame}>
          {["tl", "tr", "bl", "br"].map((k) => <View key={k} style={[s.corner, s[k]]} />)}
          <Text style={s.qrHint}>Point the camera at a QR code{"\n"}(camera is mocked in this demo)</Text>
        </View>
        <Pressable style={s.ghostBtn} onPress={() => go("send")}><Text style={s.ghostText}>Pay to a mobile number instead</Text></Pressable>
      </View>
    </View>
  );
}

function SendScreen({ form, setForm, contacts, back, proceed, error }) {
  return (
    <View style={{ flex: 1 }}>
      <TopBar title="Send money" onBack={back} />
      <ScrollView contentContainerStyle={{ padding: 16 }} keyboardShouldPersistTaps="handled">
        <Text style={s.label}>Saved contacts</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: 12 }}>
          {contacts.map((c) => (
            <Pressable key={c.mobile} style={s.chip} onPress={() => setForm((f) => ({ ...f, to: c.name }))}>
              <Text style={s.chipText}>{c.name}</Text>
            </Pressable>
          ))}
        </ScrollView>
        <Text style={s.label}>To (mobile number or contact name)</Text>
        <TextInput style={s.input} value={form.to} onChangeText={(to) => setForm((f) => ({ ...f, to }))} placeholder="98XXXXXXXX or Rohan" placeholderTextColor={C.muted} />
        <Text style={s.label}>Amount (₹)</Text>
        <TextInput style={s.input} value={String(form.amount)} onChangeText={(amount) => setForm((f) => ({ ...f, amount: amount.replace(/[^0-9]/g, "") }))} keyboardType="number-pad" placeholder="0" placeholderTextColor={C.muted} />
        <Text style={s.label}>Note (optional)</Text>
        <TextInput style={s.input} value={form.note} onChangeText={(note) => setForm((f) => ({ ...f, note }))} placeholder="What is it for?" placeholderTextColor={C.muted} />
        {error ? <Text style={s.error}>{error}</Text> : null}
        <Pressable style={s.primary} onPress={proceed}><Text style={s.primaryText}>Proceed to pay</Text></Pressable>
        <Text style={s.fine}>You will enter your UPI PIN on the next screen. Demo only.</Text>
      </ScrollView>
    </View>
  );
}

function PinScreen({ mode, form, onSubmit, back, error, busy }) {
  const [pin, setPin] = useState("");
  const press = (k) => {
    if (busy) return;
    if (k === "⌫") return setPin((p) => p.slice(0, -1));
    if (pin.length >= 4) return;
    const next = pin + k;
    setPin(next);
    if (next.length === 4) onSubmit(next);
  };
  useEffect(() => { if (error) setPin(""); }, [error]);
  const pay = mode === "pay";
  return (
    <View style={{ flex: 1 }}>
      <TopBar title={pay ? "Enter UPI PIN" : "Check balance"} onBack={back} />
      <View style={{ alignItems: "center", padding: 24 }}>
        <Text style={s.pinFor}>{pay ? `Paying ${inr(Number(form.amount))} to ${form.name || form.to}` : "Enter your UPI PIN to see your balance"}</Text>
        <View style={s.dots}>{[0, 1, 2, 3].map((i) => <View key={i} style={[s.dot, pin.length > i && { backgroundColor: C.navy }]} />)}</View>
        {error ? <Text style={s.error}>{error}</Text> : <Text style={s.fine}>Demo: any 4 digits work. Type on the keypad.</Text>}
        {busy && <ActivityIndicator color={C.navy} style={{ marginTop: 10 }} />}
      </View>
      <View style={s.pad}>
        {[["1", "2", "3"], ["4", "5", "6"], ["7", "8", "9"], ["", "0", "⌫"]].map((row, r) => (
          <View key={r} style={s.padRow}>
            {row.map((k, i) => (
              <Pressable key={i} style={s.key} disabled={!k} onPress={() => press(k)}><Text style={s.keyText}>{k}</Text></Pressable>
            ))}
          </View>
        ))}
      </View>
    </View>
  );
}

function ResultScreen({ result, goHome }) {
  return (
    <View style={s.result}>
      <Text style={[s.resultIcon, { color: result.ok ? C.green : C.red }]}>{result.ok ? "✓" : "×"}</Text>
      <Text style={s.resultTitle}>{result.ok ? "Payment successful" : "Payment failed"}</Text>
      <Text style={s.resultSub}>{result.message}</Text>
      <Pressable style={[s.primary, { alignSelf: "stretch", marginTop: 28 }]} onPress={goHome}><Text style={s.primaryText}>Done</Text></Pressable>
    </View>
  );
}

function ListScreen({ title, back, children }) {
  return (
    <View style={{ flex: 1 }}>
      <TopBar title={title} onBack={back} />
      <ScrollView contentContainerStyle={{ padding: 16 }}>{children}</ScrollView>
    </View>
  );
}

function TabBar({ screen, go }) {
  const insets = useSafeAreaInsets();
  const tab = (id, icon, label) => (
    <Pressable key={id} style={s.tab} onPress={() => go(id)} accessibilityLabel={label}>
      <Text style={{ fontSize: 20, opacity: screen === id ? 1 : 0.5 }}>{icon}</Text>
      <Text style={[s.tabText, screen === id && { color: C.navy, fontWeight: "700" }]}>{label}</Text>
    </Pressable>
  );
  return (
    <View style={[s.tabBar, { paddingBottom: Math.max(insets.bottom, 8) }]}>
      {tab("home", "🏠", "Home")}{tab("qr", "📷", "Scan")}{tab("history", "🧾", "History")}{tab("account", "👤", "Account")}
    </View>
  );
}

function ConfirmDialog({ dlg }) {
  return (
    <Modal transparent visible={!!dlg} animationType="fade" onRequestClose={() => dlg?.onCancel()}>
      <View style={s.scrim}>
        <View style={s.dialog}>
          <Text style={s.dialogTitle}>Please confirm</Text>
          <Text style={s.dialogBody}>{dlg?.summary}.</Text>
          <Text style={s.fine}>You can tap a button or say “yes” or “no”. You will enter your PIN next.</Text>
          <View style={{ flexDirection: "row", gap: 12, marginTop: 16 }}>
            <Pressable style={[s.dialogBtn, { backgroundColor: "#e4e9f0" }]} onPress={() => dlg?.onCancel()}><Text style={[s.primaryText, { color: C.text }]}>Cancel</Text></Pressable>
            <Pressable style={[s.dialogBtn, { backgroundColor: C.navy }]} onPress={() => dlg?.onConfirm()}><Text style={s.primaryText}>Confirm</Text></Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );
}

// ---------- the app ----------
function Main() {
  const [home, setHome] = useState(null);
  const [error, setError] = useState(null);
  const [screen, setScreen] = useState("home");
  const [form, setForm] = useState({ to: "", amount: "", note: "" });
  const [pinMode, setPinMode] = useState(null);       // "pay" | "balance"
  const [pinError, setPinError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [sendError, setSendError] = useState(null);
  const [result, setResult] = useState({ ok: true, message: "" });
  const [txns, setTxns] = useState([]);
  const [account, setAccount] = useState(null);
  const [lastEvent, setLastEvent] = useState("");
  const [toast, setToast] = useState(null);
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [dlg, setDlg] = useState(null);
  const dock = useRef(null);
  const dlgTimer = useRef(null);
  const stack = useRef([]);
  const { height } = useWindowDimensions();
  const dockHeight = Math.min(300, Math.max(230, Math.round(height * 0.33)));

  const notice = useCallback((m) => { setToast(m); setTimeout(() => setToast(null), 2500); }, []);
  const refreshHome = useCallback(async () => { try { const h = await get("/api/home"); if (!h || !h.user) throw new Error("Unexpected /api/home reply (wrong BACKEND_URL?)"); setHome(h); setError(null); } catch (e) { setError(String((e && e.message) || e)); } }, []);
  useEffect(() => { refreshHome(); const t = setInterval(() => { if (!home) refreshHome(); }, 4000); return () => clearInterval(t); }, [home === null]);

  // ---- navigation ----
  const go = (next) => {
    if (next === screen) return;
    if (next === "home") { stack.current = []; setPinMode(null); setScreen("home"); refreshHome(); return; }
    stack.current.push(screen);
    setScreen(next);
    if (next === "history") get("/api/transactions").then((r) => setTxns(r.transactions)).catch(() => {});
    if (next === "account") get("/api/account").then(setAccount).catch(() => {});
  };
  const back = () => {
    if (screen === "result") return go("home");
    const prev = stack.current.pop();
    if (!prev) return false;
    if (screen === "pin") { setPinMode(null); setPinError(null); }
    setScreen(prev);
    return true;
  };
  const openPin = (mode) => { setPinError(null); setPinMode(mode); stack.current.push(screen); setScreen("pin"); };

  // ---- actions (touch and voice share these) ----
  const proceed = async () => {
    setSendError(null);
    const amount = Number(form.amount);
    if (!form.to.trim()) return setSendError("Enter a mobile number or pick a contact.");
    if (!(amount >= 1 && amount <= 100000)) return setSendError("Enter an amount between ₹1 and ₹1,00,000.");
    const who = await post("/api/resolve", { to: form.to });
    if (!who.ok) return setSendError("Enter a 10 digit mobile number or a saved contact name.");
    setForm((f) => ({ ...f, mobile: who.mobile, name: who.name }));
    openPin("pay");
  };

  const submitPin = async (pin) => {
    setBusy(true); setPinError(null);
    try {
      if (pinMode === "balance") {
        const r = await post("/api/balance/verify", { pin });
        if (!r.ok) return setPinError(r.message);
        setHome(r.home); setLastEvent("The user entered their PIN. The balance is now shown on screen; read it with the balance query.");
        setPinMode(null); setScreen(stack.current.pop() || "home");
      } else {
        const r = await post("/api/send", { to: form.mobile || form.to, amount: Number(form.amount), note: form.note, pin });
        setHome(r.home); setResult({ ok: r.ok, message: r.message });
        setLastEvent(r.ok ? `Payment of ${rupees(form.amount)} to ${form.name || form.to} completed.` : `Payment failed: ${r.message}`);
        stack.current = []; setPinMode(null); setScreen("result");
        if (r.ok) setForm({ to: "", amount: "", note: "" });
      }
    } catch (e) { setPinError("Can't reach the server."); } finally { setBusy(false); }
  };

  const hideBalance = async () => { const r = await post("/api/balance/hide"); setHome(r.home); };

  // ---- voice: context out, handlers in. Handlers read the latest state through a ref. ----
  const A = useRef({});
  A.current = { go, back, openPin, hideBalance, refreshHome, screen, setForm };

  const context = useMemo(() => {
    const values = {};
    if (form.to) values.recipient = form.to;
    if (form.amount) values.amount = Number(form.amount);
    if (form.note) values.note = form.note;
    return { screen, values, display: { balance_status: home?.balance_visible ? "shown" : "hidden", ...(lastEvent ? { last_event: lastEvent } : {}) } };
  }, [screen, form.to, form.amount, form.note, home?.balance_visible, lastEvent]);

  const router = useMemo(() => {
    const nav = (id, label) => () => { A.current.go(id); return done(`Opened ${label}.`); };
    return createRouter({
      controls: {
        recipient: ({ value }) => { A.current.setForm((f) => ({ ...f, to: value })); return done(`Recipient set to ${value}.`); },
        amount: ({ value }) => { A.current.setForm((f) => ({ ...f, amount: String(value) })); return done(`Amount set to ${rupees(value)}.`); },
        note: ({ value }) => { A.current.setForm((f) => ({ ...f, note: value })); return done(`Note set to ${value}.`); },
      },
      actions: {
        // The platform already got the user's yes. The PIN is still tap-only: we open the PIN screen and stop.
        send_money: async ({ to, amount, note }) => {
          const who = await post("/api/resolve", { to }, true);
          if (!who.ok) return failed(`I could not find ${to}. Say a saved contact name or a 10 digit mobile number.`);
          if (!(amount >= 1 && amount <= 100000)) return failed("The amount must be between 1 and 1 lakh rupees.");
          A.current.setForm({ to: who.name, mobile: who.mobile, name: who.name, amount: String(amount), note: note || "" });
          A.current.openPin("pay");
          return needsUser(`Payment of ${rupees(amount)} to ${who.name} is ready. Ask the user to enter their UPI PIN on the screen to complete it.`);
        },
        hide_balance: async () => { await A.current.hideBalance(); return done("Balance hidden."); },
      },
      queries: {
        balance: async () => {
          const h = await get("/api/home");
          if (h.balance_visible) return done(`Your balance is ${rupees(h.balance)}.`);
          A.current.openPin("balance");
          return needsUser("The balance is hidden. Ask the user to enter their UPI PIN on the screen to see it, then ask again.");
        },
        recent_transactions: async () => done((await get("/api/transactions")).spoken),
        account_info: async () => done((await get("/api/account")).spoken),
      },
      destinations: {
        scan_qr: nav("qr", "the QR scanner"),
        send: nav("send", "the send money screen"),
        history: nav("history", "your payment history"),
        account: nav("account", "your account"),
        home: () => { A.current.go("home"); return done("Opened the home screen."); },
        back: () => (A.current.back() === false ? failed("Already at the start.") : done("Went back.")),
      },
    });
  }, []);

  const getVoiceUrl = useCallback(async () => {
    const r = await fetch(BACKEND_URL + "/api/voice-session", { method: "POST" });
    if (!r.ok) throw new Error("HTTP " + r.status);
    return (await r.json()).voice_url;
  }, []);
  const closeDlg = () => { clearTimeout(dlgTimer.current); setDlg(null); };
  const onVoicePending = ({ token, summary, expires_in }) => {
    clearTimeout(dlgTimer.current);
    setDlg({ summary, onConfirm: () => { closeDlg(); dock.current?.confirm(token); }, onCancel: () => { closeDlg(); dock.current?.cancel(token); } });
    dlgTimer.current = setTimeout(() => setDlg(null), (expires_in || 60) * 1000);
  };
  const askVoice = async () => { if (await requestMic()) setVoiceOpen(true); };

  useEffect(() => {
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (screen !== "home") { back(); return true; }
      if (voiceOpen) { setVoiceOpen(false); return true; }
      return false;
    });
    return () => sub.remove();
  }, [screen, voiceOpen]);

  if (!home) {
    return (
      <View style={[s.root, { alignItems: "center", justifyContent: "center", backgroundColor: C.navy }]}>
        <ActivityIndicator color={C.cyan} size="large" />
        <Text style={s.waking}>Connecting to the server…{"\n"}The first start can take up to a minute.</Text>
        <Text style={s.wakingUrl}>{BACKEND_URL}</Text>
        {BACKEND_URL.includes("YOUR-PAY-BACKEND") && <Text style={s.wakingErr}>config.js still has the placeholder URL. Set BACKEND_URL, then reload.</Text>}
        {error && <Text style={s.wakingErr}>Last error: {error}</Text>}
      </View>
    );
  }

  const showTabs = ["home", "qr", "history", "account"].includes(screen);
  return (
    <View style={s.root}>
      <StatusBar barStyle="light-content" backgroundColor="transparent" translucent />
      <View style={{ flex: 1 }}>
        {screen === "home" && <HomeScreen home={home} go={go} askVoice={askVoice} openBalance={() => (home.balance_visible ? null : openPin("balance"))} hideBalance={hideBalance} notice={notice} />}
        {screen === "qr" && <QrScreen go={go} back={back} />}
        {screen === "send" && <SendScreen form={form} setForm={setForm} contacts={home.contacts} back={back} proceed={proceed} error={sendError} />}
        {screen === "pin" && <PinScreen mode={pinMode} form={form} onSubmit={submitPin} back={back} error={pinError} busy={busy} />}
        {screen === "result" && <ResultScreen result={result} goHome={() => go("home")} />}
        {screen === "history" && <ListScreen title="Payment history" back={back}><View style={s.card}>{txns.map((t) => <TxnRow key={t.id} t={t} />)}</View></ListScreen>}
        {screen === "account" && (
          <ListScreen title="My account" back={back}>
            <View style={s.card}>
              {account && [["Name", account.user.name], ["Mobile", account.user.mobile], ["UPI ID", account.user.upi_id], ["Bank", `${account.user.bank} ••${account.user.account_tail}`]].map(([k, v]) => (
                <View key={k} style={s.kv}><Text style={s.muted}>{k}</Text><Text style={s.kvVal}>{v}</Text></View>
              ))}
            </View>
          </ListScreen>
        )}
        {toast && <View style={s.toast}><Text style={s.toastText}>{toast}</Text></View>}
      </View>

      {showTabs && !voiceOpen && <TabBar screen={screen} go={go} />}
      {voiceOpen && (
        <VoiceDock ref={dock} height={dockHeight} getVoiceUrl={getVoiceUrl} onCall={router} context={context}
          onPending={onVoicePending} onPendingClear={closeDlg} onClose={() => { setVoiceOpen(false); closeDlg(); }} />
      )}
      <ConfirmDialog dlg={dlg} />
    </View>
  );
}

export default function App() {
  return <SafeAreaProvider><Main /></SafeAreaProvider>;
}

// ---------- styles ----------
const s = StyleSheet.create({
  root: { flex: 1, backgroundColor: C.bg },
  waking: { color: "#cfe3ff", textAlign: "center", marginTop: 18, lineHeight: 22 },
  wakingUrl: { color: "#8fb0e6", textAlign: "center", marginTop: 14, fontSize: 12, paddingHorizontal: 24 },
  wakingErr: { color: "#ffb4b4", textAlign: "center", marginTop: 10, fontSize: 13, lineHeight: 19, paddingHorizontal: 24 },
  muted: { color: C.muted, fontSize: 13 },
  fine: { color: C.muted, fontSize: 12, textAlign: "center", marginTop: 10 },
  error: { color: C.red, fontSize: 13, marginTop: 10, textAlign: "center" },
  link: { color: C.cyan, fontSize: 14, fontWeight: "700" },

  hero: { backgroundColor: C.navy, paddingHorizontal: 16, paddingBottom: 18, borderBottomLeftRadius: 24, borderBottomRightRadius: 24 },
  heroTop: { flexDirection: "row", alignItems: "center" },
  avatarBig: { width: 42, height: 42, borderRadius: 21, backgroundColor: C.cyan, alignItems: "center", justifyContent: "center" },
  avatarBigText: { color: C.navy, fontSize: 20, fontWeight: "800" },
  heroName: { color: "#fff", fontSize: 20, fontWeight: "800" },
  heroSub: { color: "#9fc3f5", fontSize: 13 },
  ask: { backgroundColor: "#0a3d94", borderRadius: 18, paddingHorizontal: 14, paddingVertical: 8 },
  askText: { color: "#fff", fontWeight: "700" },
  balanceCard: { backgroundColor: C.card, borderRadius: 16, padding: 16, marginTop: 16 },
  balanceRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginTop: 6 },
  balance: { fontSize: 28, fontWeight: "800", color: C.text },
  balanceHidden: { fontSize: 28, fontWeight: "800", color: C.muted, letterSpacing: 2 },

  section: { color: C.text, fontSize: 15, fontWeight: "700", marginTop: 20, marginBottom: 10, marginHorizontal: 16 },
  sectionRow: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingRight: 16 },
  tileRow: { flexDirection: "row", paddingHorizontal: 10 },
  tile: { flex: 1, alignItems: "center", paddingHorizontal: 4 },
  tileIcon: { width: 56, height: 56, borderRadius: 16, backgroundColor: "#e3f4fd", alignItems: "center", justifyContent: "center" },
  tileLabel: { color: C.text, fontSize: 12, textAlign: "center", marginTop: 6, fontWeight: "600" },
  card: { backgroundColor: C.card, borderRadius: 16, marginHorizontal: 16, paddingHorizontal: 12 },
  txn: { flexDirection: "row", alignItems: "center", paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: C.line },
  avatar: { width: 38, height: 38, borderRadius: 19, backgroundColor: "#e3f4fd", alignItems: "center", justifyContent: "center", marginRight: 12 },
  avatarText: { color: C.navy, fontWeight: "800" },
  txnName: { color: C.text, fontWeight: "600", fontSize: 15 },
  txnAmt: { color: C.text, fontWeight: "700" },

  topBar: { backgroundColor: C.navy, flexDirection: "row", alignItems: "center", gap: 14, paddingHorizontal: 16, paddingBottom: 14 },
  topBack: { color: "#fff", fontSize: 28 },
  topTitle: { color: "#fff", fontSize: 18, fontWeight: "700" },

  label: { color: C.muted, fontSize: 13, marginTop: 12, marginBottom: 6 },
  input: { backgroundColor: C.card, borderRadius: 12, borderWidth: 1, borderColor: C.line, paddingHorizontal: 14, paddingVertical: 12, fontSize: 16, color: C.text },
  chip: { backgroundColor: "#e3f4fd", borderRadius: 18, paddingHorizontal: 16, paddingVertical: 8, marginRight: 8 },
  chipText: { color: C.navy, fontWeight: "700" },
  primary: { backgroundColor: C.navy, borderRadius: 14, height: 52, alignItems: "center", justifyContent: "center", marginTop: 22 },
  primaryText: { color: "#fff", fontSize: 16, fontWeight: "700" },
  ghostBtn: { marginTop: 24, borderWidth: 1, borderColor: "#4b5a6b", borderRadius: 14, paddingHorizontal: 18, paddingVertical: 12 },
  ghostText: { color: "#cfd8e3", fontWeight: "600" },

  qrBody: { flex: 1, alignItems: "center", justifyContent: "center" },
  qrFrame: { width: 250, height: 250, alignItems: "center", justifyContent: "center" },
  qrHint: { color: "#9fb0c3", textAlign: "center", lineHeight: 20 },
  corner: { position: "absolute", width: 40, height: 40, borderColor: C.cyan },
  tl: { top: 0, left: 0, borderTopWidth: 4, borderLeftWidth: 4 },
  tr: { top: 0, right: 0, borderTopWidth: 4, borderRightWidth: 4 },
  bl: { bottom: 0, left: 0, borderBottomWidth: 4, borderLeftWidth: 4 },
  br: { bottom: 0, right: 0, borderBottomWidth: 4, borderRightWidth: 4 },

  pinFor: { color: C.text, fontSize: 16, fontWeight: "600", textAlign: "center" },
  dots: { flexDirection: "row", gap: 16, marginTop: 20 },
  dot: { width: 18, height: 18, borderRadius: 9, borderWidth: 2, borderColor: C.navy },
  pad: { marginTop: "auto", paddingBottom: 20 },
  padRow: { flexDirection: "row", justifyContent: "space-around" },
  key: { width: 90, height: 64, alignItems: "center", justifyContent: "center" },
  keyText: { fontSize: 26, color: C.text, fontWeight: "600" },

  result: { flex: 1, alignItems: "center", justifyContent: "center", padding: 28 },
  resultIcon: { fontSize: 72, fontWeight: "300" },
  resultTitle: { color: C.text, fontSize: 24, fontWeight: "800", marginTop: 6 },
  resultSub: { color: C.muted, fontSize: 15, textAlign: "center", lineHeight: 22, marginTop: 10 },

  kv: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: C.line },
  kvVal: { color: C.text, fontWeight: "600" },

  tabBar: { flexDirection: "row", backgroundColor: C.card, borderTopWidth: 1, borderTopColor: C.line, paddingTop: 8 },
  tab: { flex: 1, alignItems: "center" },
  tabText: { fontSize: 11, color: C.muted, marginTop: 2 },

  toast: { position: "absolute", left: 16, right: 16, bottom: 12, backgroundColor: "#1b2733", borderRadius: 12, padding: 12 },
  toastText: { color: "#fff", textAlign: "center" },

  scrim: { flex: 1, backgroundColor: "rgba(0,0,0,0.5)", justifyContent: "center", padding: 24 },
  dialog: { backgroundColor: "#fff", borderRadius: 20, padding: 22 },
  dialogTitle: { color: C.text, fontSize: 20, fontWeight: "800" },
  dialogBody: { color: C.text, fontSize: 16, lineHeight: 23, marginTop: 10 },
  dialogBtn: { flex: 1, height: 48, borderRadius: 12, alignItems: "center", justifyContent: "center" },
});
