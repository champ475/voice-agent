"""Per-tenant audit trail. Logs WHAT happened (tool, id, decision, status), never argument values, so no PII."""
import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
_mem: dict[str, deque] = defaultdict(lambda: deque(maxlen=500))


def record(tenant: str, sid: str, **fields):
    entry = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "sid": sid, **fields}
    _mem[tenant].append(entry)
    try:
        (DATA_DIR / "audit").mkdir(parents=True, exist_ok=True)
        with open(DATA_DIR / "audit" / f"{tenant}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass   # read-only disk: the in-memory trail still works


def recent(tenant: str, n: int = 100) -> list[dict]:
    return list(_mem[tenant])[-n:][::-1]
