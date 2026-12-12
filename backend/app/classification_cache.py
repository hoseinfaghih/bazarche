"""Persist validated classification results without storing message text."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from .classification_prompt import SYSTEM_PROMPT
from .config import CATEGORIES, SEVERITIES, Settings
from .llm import Classification

_PROMPT_VERSION = hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest()


def cache_key(payload: dict[str, str], settings: Settings) -> str:
    scope = {
        "endpoint": (settings.llm_base_url or "").rstrip("/"),
        "model": settings.llm_model,
        "prompt_version": _PROMPT_VERSION,
        "input": payload,
    }
    data = json.dumps(scope, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


class ClassificationCache:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, timeout=1)
        try:
            with self._db:
                self._db.execute("""
                    CREATE TABLE IF NOT EXISTS classifications (
                        cache_key TEXT PRIMARY KEY,
                        category TEXT NOT NULL,
                        severity TEXT NOT NULL
                    )
                """)
        except sqlite3.Error:
            self._db.close()
            raise

    def get(self, key: str) -> Classification | None:
        row = self._db.execute(
            "SELECT category, severity FROM classifications WHERE cache_key = ?", (key,)
        ).fetchone()
        if row is not None and row[0] in CATEGORIES and row[1] in SEVERITIES:
            return Classification(*row)
        return None

    def put(self, results: dict[str, Classification]) -> None:
        with self._db:
            self._db.executemany(
                """INSERT INTO classifications (cache_key, category, severity)
                   VALUES (?, ?, ?)
                   ON CONFLICT(cache_key) DO UPDATE SET
                       category = excluded.category, severity = excluded.severity""",
                [(key, result.category, result.severity) for key, result in results.items()],
            )

    def close(self) -> None:
        self._db.close()
