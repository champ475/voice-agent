"""The product promise, as tests: the tool set is fixed and tenant-free, and the platform has no tenant vocabulary."""
import json
import re
from pathlib import Path

from gateway import policy

ROOT = Path(__file__).resolve().parents[2]
PLATFORM = ROOT / "platform"
TOOLS = PLATFORM / "agent" / "tools.json"


def test_tool_definitions_match_the_gateway_exactly():
    tools = json.loads(TOOLS.read_text(encoding="utf-8"))["tools"]
    assert [t["name"] for t in tools] == policy.TOOLS and len(tools) == 9


def test_voice_page_registers_exactly_the_same_tools():
    html = (PLATFORM / "voice" / "voice.html").read_text(encoding="utf-8")
    m = re.search(r"const TOOLS = \[(.*?)\];", html, re.S)
    assert re.findall(r'"(\w+)"', m.group(1)) == policy.TOOLS


def test_all_tool_parameters_are_strings():
    for t in json.loads(TOOLS.read_text(encoding="utf-8"))["tools"]:
        assert all(isinstance(v, str) for v in t["parameters"].values())


def test_tenants_cannot_define_tools():
    for tenant in (ROOT / "tenants").glob("*"):
        assert not list(tenant.rglob("tools.json")), f"{tenant.name} must not define tools"
        mf = tenant / "backend" / "manifest.json"
        if mf.exists():
            assert "tools" not in json.loads(mf.read_text(encoding="utf-8"))


# words that belong to a tenant's domain; the platform must stay free of them
FORBIDDEN = re.compile(r"\b(loan|emi|tenure|offer|upi|paytm|piramal|rupee|lakh|wallet|balance)s?\b", re.I)


def test_platform_code_has_no_tenant_vocabulary():
    bad = []
    for p in PLATFORM.rglob("*"):
        if not p.is_file() or "tests" in p.parts or "data" in p.parts or "__pycache__" in p.parts:
            continue
        if p.suffix not in {".py", ".json", ".html", ".md", ".js"}:
            continue
        for n, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            if FORBIDDEN.search(line):
                bad.append(f"{p.relative_to(ROOT)}:{n}: {line.strip()[:80]}")
    assert not bad, "\n".join(bad)
