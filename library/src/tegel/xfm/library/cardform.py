"""Organize cards from ``card.yaml``.

Fields are slots of ``XfmRawScan``. The visual, when set, is one assembled
array of the scan zarr described in ``raw.yaml``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from tegel.xfm.dataserver.zarrfile import load_zarr


def load_card(card_path: Path, schema_path: Path) -> dict[str, Any]:
    """Title, field rows, and the optional array to draw on the card."""
    spec = yaml.safe_load(card_path.read_text(encoding="utf-8"))
    schema = yaml.safe_load(schema_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict):
        raise ValueError("card.yaml must be a mapping")
    if spec.get("schema_id") != schema.get("id"):
        raise ValueError("card.yaml schema_id does not match the schema")
    attributes = schema["classes"]["XfmRawScan"]["attributes"]
    zarr = load_zarr(schema_path)
    title = str(spec.get("title") or "").strip()
    if title not in attributes:
        raise ValueError(f"{title or '?'} is not an attribute of XfmRawScan")
    fields = [_field(item, attributes) for item in spec.get("fields") or []]
    return {
        "title": title,
        "title_label": _label(spec.get("title_label"), attributes[title], title),
        "fields": fields,
        "visual": _visual(spec.get("visual"), zarr),
    }


def _field(item: Any, attributes: dict[str, Any]) -> dict[str, str]:
    if not isinstance(item, dict):
        raise ValueError("a card field must be a mapping")
    name = str(item.get("name") or "").strip()
    if name not in attributes:
        raise ValueError(f"{name or '?'} is not an attribute of XfmRawScan")
    return {"name": name, "label": _label(item.get("label"), attributes[name], name)}


def _visual(value: Any, zarr: dict[str, Any]) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or not str(value.get("array") or "").strip():
        raise ValueError("visual needs an array")
    name = str(value["array"]).strip()
    found = next((array for array in zarr["arrays"] if array["name"] == name), None)
    if found is None:
        raise ValueError(f"{name} is not an assembled array of the zarr")
    part = found["part"].replace("{level}", "0")
    if "{" in part:
        raise ValueError(f"{name} names a group of arrays; pick one array")
    return {"array": name, "part": part, "role": found["role"], "crop": _crop(value)}


def _crop(value: dict[str, Any]) -> dict[str, int]:
    """Central window of the map. Omitted sizes are 100 pixels."""
    raw = value.get("crop")
    if raw is None:
        return {"height": 100, "width": 100}
    if not isinstance(raw, dict):
        raise ValueError("visual crop must be a height and a width")
    return {
        "height": _pixels(raw.get("height"), "height"),
        "width": _pixels(raw.get("width"), "width"),
    }


def _pixels(value: Any, name: str) -> int:
    if value is None:
        return 100
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"visual crop {name} must be a positive number of pixels")
    return value


def _label(given: Any, slot: Any, name: str) -> str:
    if isinstance(given, str) and given.strip():
        return given.strip()
    description = slot.get("description") if isinstance(slot, dict) else None
    if isinstance(description, str) and description:
        return description
    return name.replace("_", " ")
