"""Append-only decision journal (JSONL).

Every cycle writes one record: timestamp, prices, signals, risk verdicts,
fills, and equity. The journal is the agent's memory and its audit trail —
anyone can replay it and see exactly why the agent did what it did. Records
are only ever appended, never edited.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Journal:
    def __init__(self, path: str) -> None:
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)

    def append(self, record: dict) -> None:
        record = {"ts": utc_now(), **record}
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")

    def read_all(self) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        out = []
        with open(self.path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out
