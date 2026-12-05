"""An append-only, hash-chained audit log in JSON Lines. It records IDs only, never tokens or text."""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

GENESIS = "0" * 64
_FORBIDDEN = frozenset({"token", "access_token", "password", "authorization", "text"})


def _digest(entry: dict[str, Any]) -> str:
    body = json.dumps(entry, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(body.encode()).hexdigest()


class AuditLog:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._last = self._read_last_hash()

    @property
    def path(self) -> Path:
        return self._path

    def _read_last_hash(self) -> str:
        if not self._path.exists():
            return GENESIS
        last = GENESIS
        with self._path.open() as handle:
            for line in handle:
                if line.strip():
                    last = json.loads(line)["hash"]
        return last

    def record(self, event: str, **fields: Any) -> dict[str, Any]:
        bad = _FORBIDDEN.intersection(k.lower() for k in fields)
        if bad:
            raise ValueError(f"audit fields may not include {sorted(bad)}")
        with self._lock:
            entry: dict[str, Any] = {"ts": datetime.now(UTC).isoformat(), "event": event, **fields, "prev": self._last}
            entry["hash"] = _digest(entry)
            with self._path.open("a") as handle:
                handle.write(json.dumps(entry, sort_keys=True, default=str) + "\n")
            self._last = entry["hash"]
            return entry

    @staticmethod
    def verify(path: Path) -> tuple[bool, int]:
        """Return (intact, entries). Any edit, removal or reorder breaks the chain."""
        if not path.exists():
            return True, 0
        prev = GENESIS
        count = 0
        with path.open() as handle:
            for line in handle:
                if not line.strip():
                    continue
                entry = json.loads(line)
                stored = entry.pop("hash", None)
                if entry.get("prev") != prev or _digest(entry) != stored:
                    return False, count
                prev = stored
                count += 1
        return True, count
