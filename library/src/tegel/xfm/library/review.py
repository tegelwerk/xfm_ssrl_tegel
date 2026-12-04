"""The inspect review stored beside a scan crate.

Tiled lists ``review.json`` as a bytes part of the same record, so the choices
and the note come back the next time the scan is opened.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REVIEW = "review.json"


def read_review(crate: Path) -> dict[str, Any]:
    path = crate / REVIEW
    if not path.is_file():
        return {"sections": {}, "note": ""}
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"sections": {}, "note": ""}
    if not isinstance(body, dict):
        return {"sections": {}, "note": ""}
    sections = body.get("sections")
    note = body.get("note")
    cleaned: dict[str, list[str]] = {}
    if isinstance(sections, dict):
        for key, value in sections.items():
            if isinstance(key, str) and isinstance(value, list):
                cleaned[key] = [item for item in value if isinstance(item, str)]
    return {"sections": cleaned, "note": note if isinstance(note, str) else ""}


def write_review(crate: Path, record: dict[str, Any]) -> None:
    payload = {"sections": record["sections"], "note": record["note"]}
    (crate / REVIEW).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
