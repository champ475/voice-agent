"""End-to-end harness: real processes (platform + tenant backends) and a fake voice page / fake host app.

FakePage mirrors platform/voice/voice.html: agent tool call -> POST /v1/invoke -> host executes -> text back to the agent.
The host side (what the mobile app's bridge handlers do) is supplied per tenant by the test.
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Proc:
    def __init__(self, name, cwd, module, port, env):
        self.name, self.port = name, port
        self.url = f"http://127.0.0.1:{port}"
        self.log = tempfile.TemporaryFile()
        self.p = subprocess.Popen([sys.executable, "-m", "uvicorn", module, "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                                  cwd=cwd, env={**os.environ, **env}, stdout=self.log, stderr=subprocess.STDOUT)

    def wait(self, path="/health", timeout=20):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if httpx.get(self.url + path, timeout=1).status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.2)
        self.log.seek(0)
        raise RuntimeError(f"{self.name} did not start:\n{self.log.read().decode(errors='replace')}")

    def stop(self):
        self.p.terminate()
        try:
            self.p.wait(5)
        except subprocess.TimeoutExpired:
            self.p.kill()


def start_platform(keys: str) -> Proc:
    port = free_port()
    p = Proc("platform", ROOT / "platform", "gateway.main:app", port, {
        "TENANT_KEYS": keys, "DATA_DIR": tempfile.mkdtemp(), "PLATFORM_SECRET": "e2e-secret",
        "PUBLIC_URL": f"http://127.0.0.1:{port}", "ELEVENLABS_AGENT_ID": "agent_test",
    })
    p.wait()
    return p


def start_tenant(name: str, platform: Proc, key: str, extra_env: dict = None) -> Proc:
    p = Proc(name, ROOT / "tenants" / name / "backend", "main:app", free_port(),
             {"PLATFORM_URL": platform.url, "PLATFORM_TENANT_KEY": key, **(extra_env or {})})
    p.wait()
    return p


class FakePage:
    """Plays the voice page. `host(call) -> result envelope` plays the app; `context() -> dict` plays publishContext."""

    def __init__(self, platform_url: str, voice_url: str, host, context):
        self.base = platform_url
        self.token = voice_url.split("#token=", 1)[1]
        self.h = {"Authorization": f"Bearer {self.token}"}
        self.host, self.context = host, context
        self.pending = None          # token the app's dialog would hold
        self.executed = []           # calls that reached the host

    def invoke(self, tool, args=None, source="voice") -> dict:
        r = httpx.post(self.base + "/v1/invoke", headers=self.h, timeout=10,
                       json={"tool": tool, "args": args or {}, "context": self.context(), "source": source})
        r.raise_for_status()
        return r.json()

    def tool(self, name, source="voice", **params) -> str:
        d = self.invoke(name, params, source)
        if d["decision"] == "say":
            return d["spoken"]
        if d["decision"] == "confirm":
            self.pending = d["token"]
            return d["spoken"]
        self.pending = None
        self.executed.append(d["call"])
        res = self.host(d["call"])
        prefix = {"failed": "FAILED: ", "needs_user_input": "ACTION NEEDED ON THE SCREEN: "}.get(res["status"], "")
        return prefix + res["spoken"]

    def bootstrap(self) -> dict:
        return httpx.get(self.base + "/v1/bootstrap", headers=self.h).json()


def open_voice(tenant: Proc, platform: Proc, host, context) -> FakePage:
    r = httpx.post(tenant.url + "/api/voice-session", timeout=15)
    r.raise_for_status()
    return FakePage(platform.url, r.json()["voice_url"], host, context)
