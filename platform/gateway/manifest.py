"""Tenant manifest: the only tenant-specific thing the platform reads.

It declares WHAT an app can do (controls, actions, queries, destinations, per screen) and the rules
around it (ranges, risk, confirmation text). The platform never holds the app's data or code.
"""
import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Control(BaseModel):
    type: Literal["number", "choice", "toggle", "text"]
    label: str
    synonyms: list[str] = []
    min: float | None = None
    max: float | None = None
    step: float | None = None
    options: list[str] | None = None      # for type=choice
    pattern: str | None = None            # for type=text (regex, full match)
    range_spoken: str | None = None       # tenant-written text used in "out of range" hints


class Action(BaseModel):
    label: str
    synonyms: list[str] = []
    risk: Literal["read", "write", "high"] = "write"
    args: dict[str, str] = {}             # name -> "string" | "number" (add "?" for optional)
    confirm_template: str | None = None   # for risk=high; may use {args.x} and {ctx.y}
    step_up: Literal["none", "device_pin"] = "none"   # informational: the app asks for the PIN by tap
    disclosure: str | None = None


class Query(BaseModel):
    label: str
    synonyms: list[str] = []
    args: dict[str, str] = {}


class Destination(BaseModel):
    label: str
    synonyms: list[str] = []


class Screen(BaseModel):
    label: str
    controls: list[str] = []
    actions: list[str] = []
    queries: list[str] = []
    destinations: list[str] = []


class Manifest(BaseModel):
    tenant: str
    name: str
    locale: str = "en-IN"
    screens: dict[str, Screen]            # key "*" = available on every screen
    controls: dict[str, Control] = {}
    actions: dict[str, Action] = {}
    queries: dict[str, Query] = {}
    destinations: dict[str, Destination] = {}
    glossary: dict[str, str] = {}
    context_schema: dict[str, Literal["spoken_ok", "never_send"]] = {}
    prompt_fragment: str = ""
    first_message: str = "Hi! How can I help?"

    @model_validator(mode="after")
    def _check(self):
        for sid, sc in self.screens.items():
            for kind, ids, known in (("controls", sc.controls, self.controls), ("actions", sc.actions, self.actions),
                                     ("queries", sc.queries, self.queries), ("destinations", sc.destinations, self.destinations)):
                for i in ids:
                    if i not in known:
                        raise ValueError(f"screen '{sid}' references unknown {kind[:-1]} '{i}'")
        for aid, a in self.actions.items():
            if a.risk == "high" and not a.confirm_template:
                raise ValueError(f"high-risk action '{aid}' needs a confirm_template")
        for cid, c in self.controls.items():
            if c.type == "choice" and not c.options:
                raise ValueError(f"choice control '{cid}' needs options")
            if c.pattern:
                re.compile(c.pattern)
        return self

    # ---------- lookups ----------
    def available(self, screen: str) -> Screen | None:
        """What the voice agent may use on `screen` (screen items plus the '*' items)."""
        sc = self.screens.get(screen)
        if sc is None:
            return None
        star = self.screens.get("*") or Screen(label="")
        return Screen(
            label=sc.label,
            controls=[*sc.controls, *[x for x in star.controls if x not in sc.controls]],
            actions=[*sc.actions, *[x for x in star.actions if x not in sc.actions]],
            queries=[*sc.queries, *[x for x in star.queries if x not in sc.queries]],
            destinations=[*sc.destinations, *[x for x in star.destinations if x not in sc.destinations]],
        )


def norm(text: str) -> str:
    return re.sub(r"[\s_\-]+", " ", str(text).strip().lower())


def resolve(text: str, items: dict, allowed: list[str] | None = None) -> str | None:
    """Map what the model said ('power level', 'start_job') to a manifest id. Exact on id/label/synonym first."""
    ids = [i for i in items if allowed is None or i in allowed]
    t = norm(text)
    for i in ids:
        names = {norm(i), norm(items[i].label), *(norm(s) for s in items[i].synonyms)}
        if t in names:
            return i
    hits = [i for i in ids if len(t) >= 3 and any(t in n or n in t for n in
            {norm(i), norm(items[i].label), *(norm(s) for s in items[i].synonyms)} if len(n) >= 3)]
    return hits[0] if len(hits) == 1 else None
