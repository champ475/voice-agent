"""Generic policy: turns one of the 9 tool calls into a decision, using only the manifest and the screen context.

Decisions (dicts):
  {"decision": "say",     "ok": bool, "spoken": str}                       answered here, nothing to run
  {"decision": "execute", "ok": True, "call": {kind, id, args}}            the app must run it
  {"decision": "confirm", "ok": True, "call": {...}, "summary": str}       high risk: needs confirmation first
The platform never sees business data: values come from the app's published context (allow-listed fields only).
"""
import json
import re

from .manifest import Manifest, norm, resolve

TOOLS = ["get_context", "set_control", "adjust_control", "perform_action", "navigate", "query", "explain", "confirm", "cancel"]
STATE_CHANGING = {"set_control", "adjust_control", "action", "navigate"}


def say(spoken: str, ok: bool = True) -> dict:
    return {"decision": "say", "ok": ok, "spoken": spoken}


def execute(kind: str, id_: str, args: dict) -> dict:
    return {"decision": "execute", "ok": True, "call": {"kind": kind, "id": id_, "args": args}}


# ---------- context ----------
def clean_context(m: Manifest, ctx: dict | None) -> dict:
    """Allow-list: only fields the manifest marks spoken_ok survive. Everything else is dropped on ingest."""
    ctx = ctx or {}
    ok = {k for k, v in m.context_schema.items() if v == "spoken_ok"}
    return {
        "screen": str(ctx.get("screen", "")),
        "values": {k: v for k, v in (ctx.get("values") or {}).items() if k in ok},
        "display": {k: str(v) for k, v in (ctx.get("display") or {}).items() if k in ok},
    }


def describe_screen(m: Manifest, screen: str) -> str:
    a = m.available(screen)
    if a is None:
        return ""
    parts = []
    if a.controls:
        parts.append("settings you can change: " + "; ".join(
            m.controls[c].label + (f" ({m.controls[c].range_spoken})" if m.controls[c].range_spoken else "") for c in a.controls))
    if a.actions:
        parts.append("actions: " + "; ".join(m.actions[x].label for x in a.actions))
    if a.queries:
        parts.append("information you can ask for: " + "; ".join(m.queries[q].label for q in a.queries))
    if a.destinations:
        parts.append("places you can go: " + "; ".join(m.destinations[d].label for d in a.destinations))
    return f"On the {a.label} screen, " + ". ".join(parts) + "." if parts else f"On the {a.label} screen there is nothing to do by voice."


def describe_all(m: Manifest) -> str:
    return " ".join(describe_screen(m, s) for s in m.screens if s != "*")


# ---------- helpers ----------
def parse_args(raw) -> tuple[dict | None, str | None]:
    if raw is None or raw == "":
        return {}, None
    if isinstance(raw, dict):
        return raw, None
    try:
        v = json.loads(raw)
        if isinstance(v, dict):
            return v, None
    except Exception:
        pass
    return None, "The arguments must be a JSON object, for example {\"name\": \"value\"}."


def to_number(v) -> float | None:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    try:
        return float(re.sub(r"[,\s₹$]", "", str(v)))
    except ValueError:
        return None


def clean_num(x: float):
    return int(x) if float(x).is_integer() else x


def coerce_args(spec: dict[str, str], args: dict) -> tuple[dict | None, str | None]:
    extra = set(args) - set(spec)
    if extra:
        return None, f"Unknown argument(s): {', '.join(sorted(extra))}. Allowed: {', '.join(spec) or 'none'}."
    out = {}
    for name, typ in spec.items():
        optional = typ.endswith("?")
        base = typ.rstrip("?")
        if name not in args or args[name] in (None, ""):
            if optional:
                continue
            return None, f"Missing '{name}'. Ask the user for it."
        if base == "number":
            n = to_number(args[name])
            if n is None:
                return None, f"'{name}' must be a number."
            out[name] = clean_num(n)
        else:
            out[name] = str(args[name]).strip()
    return out, None


def _fill(template: str, args: dict, ctx: dict) -> str:
    def sub(mt):
        src, key = mt.group(1), mt.group(2)
        if src == "args":
            return str(args.get(key, ""))
        return str(ctx["display"].get(key, ctx["values"].get(key, "")))
    return re.sub(r"\{(args|ctx)\.(\w+)\}", sub, template)


def _not_here(m: Manifest, what: str, screen: str) -> dict:
    a = m.available(screen)
    return say(f"FAILED: '{what}' is not available on the {a.label} screen. " + describe_screen(m, screen), ok=False)


# ---------- the evaluator ----------
def evaluate(m: Manifest, tool: str, args_raw, context: dict | None) -> dict:
    ctx = clean_context(m, context)
    screen = ctx["screen"]

    if tool not in TOOLS:
        return say(f"FAILED: unknown tool '{tool}'.", ok=False)
    if m.available(screen) is None:
        return say("FAILED: I can't see which screen the app is on yet. Wait a moment and try again.", ok=False)

    a = m.available(screen)

    if tool == "get_context":
        shown = [f"{m.controls[c].label} is {ctx['display'].get(c, ctx['values'][c])}" for c in a.controls if c in ctx["values"]]
        extra = [f"{k}: {v}" for k, v in ctx["display"].items() if k not in a.controls]
        head = f"Current screen: {a.label}. " + ("; ".join(shown) + ". " if shown else "") + ("; ".join(extra) + ". " if extra else "")
        return say(head + describe_screen(m, screen))

    if tool == "explain":
        return explain(m, args_raw)

    if tool in ("set_control", "adjust_control"):
        return control(m, tool, args_raw, ctx)

    if tool == "navigate":
        d = resolve(str(args_raw or ""), m.destinations, a.destinations)
        if not d:
            return _not_here(m, str(args_raw), screen)
        return execute("navigate", d, {})

    if tool == "perform_action":
        name, params, err = split_target(args_raw)
        if err:
            return say("FAILED: " + err, ok=False)
        aid = resolve(name, m.actions, a.actions)
        if not aid:
            return _not_here(m, name, screen)
        spec = m.actions[aid]
        clean, err = coerce_args(spec.args, params)
        if err:
            return say("FAILED: " + err, ok=False)
        call = {"kind": "action", "id": aid, "args": clean}
        if spec.risk == "high":
            summary = _fill(spec.confirm_template, clean, ctx)
            return {"decision": "confirm", "ok": True, "call": call, "summary": summary, "disclosure": spec.disclosure}
        return {"decision": "execute", "ok": True, "call": call}

    if tool == "query":
        name, params, err = split_target(args_raw)
        if err:
            return say("FAILED: " + err, ok=False)
        qid = resolve(name, m.queries, a.queries)
        if not qid:
            return _not_here(m, name, screen)
        clean, err = coerce_args(m.queries[qid].args, params)
        if err:
            return say("FAILED: " + err, ok=False)
        return execute("query", qid, clean)

    return say("FAILED: unsupported call.", ok=False)   # confirm / cancel are handled by the caller


def split_target(raw) -> tuple[str, dict, str | None]:
    """perform_action/query arrive as {"action"|"item": id, "args": "<json>"}."""
    if isinstance(raw, dict):
        name = raw.get("action") or raw.get("item") or ""
        params, err = parse_args(raw.get("args"))
        return str(name), params or {}, err
    return str(raw or ""), {}, None


def explain(m: Manifest, term) -> dict:
    t = norm(term.get("term", "") if isinstance(term, dict) else term)
    key = next((k for k in m.glossary if len(t) >= 3 and (norm(k) in t or t in norm(k))), None)
    if not key:
        return say("I can explain: " + ", ".join(m.glossary) + ".", ok=bool(m.glossary))
    return say(m.glossary[key])


def control(m: Manifest, tool: str, raw, ctx: dict) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    a = m.available(ctx["screen"])
    cid = resolve(str(raw.get("control", "")), m.controls, a.controls)
    if not cid:
        return _not_here(m, str(raw.get("control", "")), ctx["screen"])
    c = m.controls[cid]
    key = "value" if tool == "set_control" else "delta"
    val = raw.get(key)

    if c.type == "number":
        n = to_number(val)
        if n is None:
            return say(f"FAILED: {c.label} needs a number.", ok=False)
        if tool == "adjust_control":
            cur = to_number(ctx["values"].get(cid))
            if cur is None:
                return say(f"FAILED: I don't know the current {c.label}. Ask for an exact value instead.", ok=False)
            if n == 0:
                return say(f"No change requested. The current {c.label} is {ctx['display'].get(cid, ctx['values'][cid])}.", ok=False)
            n = cur + n
        requested = n
        if (c.min is not None and n < c.min) or (c.max is not None and n > c.max):
            rng = c.range_spoken or f"{clean_num(c.min)} to {clean_num(c.max)}"
            return say(f"FAILED: that {c.label} is outside the allowed range ({rng}). Nothing was changed. Ask the user for a value in range.", ok=False)
        if c.step:
            n = int(n / c.step + 0.5) * c.step
            if c.min is not None:
                n = max(c.min, n)
            if c.max is not None:
                n = min(c.max, n)
        return execute("set_control", cid, {"control": cid, "value": clean_num(n), "requested": clean_num(requested)})

    if c.type == "choice":
        want = norm(val)
        digits = "".join(re.findall(r"\d+", want))
        hit = next((o for o in c.options if norm(o) == want or (digits and norm(o) == digits)), None)
        if not hit:
            return say(f"FAILED: {c.label} can be one of: {', '.join(c.options)}.", ok=False)
        return execute("set_control", cid, {"control": cid, "value": hit})

    if c.type == "toggle":
        w = norm(val)
        if w in ("on", "true", "yes", "enable", "enabled", "1"):
            return execute("set_control", cid, {"control": cid, "value": True})
        if w in ("off", "false", "no", "disable", "disabled", "0"):
            return execute("set_control", cid, {"control": cid, "value": False})
        return say(f"FAILED: {c.label} must be on or off.", ok=False)

    text = str(val or "").strip()
    if c.pattern:
        for cand in (text, re.sub(r"[\s\-]", "", text)):
            if re.fullmatch(c.pattern, cand):
                return execute("set_control", cid, {"control": cid, "value": cand})
        return say(f"FAILED: that is not a valid {c.label}. Ask the user to say it again.", ok=False)
    return execute("set_control", cid, {"control": cid, "value": text})
