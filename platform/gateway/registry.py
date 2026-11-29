"""Tenants and their manifests.

TENANT_KEYS="id1=key1,id2=key2" (env) lists who may call the API. A tenant's backend registers its manifest with
PUT /v1/manifest (self-service onboarding). Manifests are cached on disk best-effort; if the platform restarts
and loses one, the tenant backend re-registers on the next session request (the API answers 409 until then).
"""
import json
import os
import secrets
from pathlib import Path

from .audit import DATA_DIR
from .manifest import Manifest

manifests: dict[str, Manifest] = {}


def tenant_keys() -> dict[str, str]:
    out = {}
    for pair in os.getenv("TENANT_KEYS", "").split(","):
        if "=" in pair:
            k, v = pair.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def authenticate(key: str | None) -> str | None:
    """Tenant id for an API key, else None."""
    if not key:
        return None
    for tenant, k in tenant_keys().items():
        if secrets.compare_digest(k, key):
            return tenant
    return None


def put(m: Manifest):
    manifests[m.tenant] = m
    try:
        d = DATA_DIR / "manifests"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{m.tenant}.json").write_text(m.model_dump_json(indent=1), encoding="utf-8")
    except OSError:
        pass


def get(tenant: str) -> Manifest | None:
    if tenant in manifests:
        return manifests[tenant]
    f = Path(DATA_DIR) / "manifests" / f"{tenant}.json"
    if f.exists():
        try:
            manifests[tenant] = Manifest.model_validate(json.loads(f.read_text(encoding="utf-8")))
            return manifests[tenant]
        except Exception:
            return None
    return None
