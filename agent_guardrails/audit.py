"""Append-only, hash-chained audit log in JSON Lines format."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

GENESIS = "0" * 64


def _digest(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


class AuditLog:
    """Each entry stores the previous entry's hash, so edits are detectable.

    Removing entries from the end is not detectable from the file alone.
    Forward entries to a separate, write-once store to cover that case.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line]

    def record(self, **fields: object) -> dict:
        existing = self.entries()
        entry = {
            "time": datetime.now(timezone.utc).isoformat(),
            **fields,
            "previous": existing[-1]["hash"] if existing else GENESIS,
        }
        entry["hash"] = _digest(entry)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

    def verify(self) -> bool:
        previous = GENESIS
        for entry in self.entries():
            if entry["previous"] != previous or entry["hash"] != _digest(entry):
                return False
            previous = entry["hash"]
        return True
