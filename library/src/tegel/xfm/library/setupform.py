"""Setup sections from ``setup.yaml``.

Each section is one named server. ``connect`` means Save checks the token
against that server. A section that does not connect is stored for later.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")


def load_setup_form(path: Path) -> list[dict[str, Any]]:
    """Sections, in file order, with each field's label and default."""
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    raw = spec.get("sections") if isinstance(spec, dict) else None
    if not isinstance(raw, list) or not raw:
        raise ValueError("setup.yaml needs sections")
    sections: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw:
        name = str(item.get("name", ""))
        if not _NAME.fullmatch(name):
            raise ValueError(f"invalid section name {name!r}")
        if name in seen:
            raise ValueError(f"duplicate section {name}")
        seen.add(name)
        if not isinstance(item.get("connect"), bool):
            raise ValueError(f"{name} must set connect")
        title = str(item.get("title", "")).strip()
        if not title:
            raise ValueError(f"{name} needs a title")
        fields = [_field(name, field) for field in item.get("fields") or []]
        names = [field["name"] for field in fields]
        if item["connect"] and ("url" not in names or "token_file" not in names):
            raise ValueError(f"{name} must include url and token_file")
        sections.append(
            {
                "name": name,
                "title": title,
                "description": str(item.get("description", "")).strip(),
                "connect": item["connect"],
                "fields": fields,
            }
        )
    return sections


def _field(section: str, field: dict[str, Any]) -> dict[str, Any]:
    name = str(field.get("name", ""))
    label = str(field.get("label", "")).strip()
    if not _NAME.fullmatch(name) or not label:
        raise ValueError(f"{section} has a field without a name and label")
    return {
        "name": name,
        "label": label,
        "default": str(field.get("default") or ""),
        "wide": bool(field.get("wide", False)),
    }
