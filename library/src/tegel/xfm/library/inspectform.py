"""Inspect settings, with emission lines loaded from the file they name.

``inspect.yaml`` points at an energies catalog and lists tags that can be
attached to a scan. The keV numbers stay in that catalog. A bad line or tag
is reported and skipped.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

_UNITS = {"kev": "keV", "ev": "eV"}


def load_inspect(path: Path, schema_path: Path) -> dict[str, Any]:
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    schema = yaml.safe_load(schema_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict):
        raise ValueError("inspect.yaml must be a mapping")
    if spec.get("schema_id") != schema.get("id"):
        raise ValueError("inspect.yaml schema_id does not match the schema")
    catalog = _catalog(path, spec.get("energies"))
    units = _UNITS.get(str(catalog.get("energy_units") or "").strip().casefold())
    if units is None:
        raise ValueError("the energies file energy_units must be keV or eV")
    elements, rejected = _elements(catalog.get("elements"))
    tags, tag_rejected = _tags(spec.get("tags"))
    classes, class_rejected = _classes(spec.get("classes"))
    review, review_rejected = _review(spec.get("review"))
    return {
        "energy_units": units,
        "elements": elements,
        "precrop": _precrop(spec.get("precrop")),
        "tags": tags,
        "classes": classes,
        "review": review,
        "rejected": rejected + tag_rejected + class_rejected + review_rejected,
    }


def _catalog(path: Path, name: Any) -> dict[str, Any]:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("inspect.yaml energies must name an energies file")
    relative = Path(name.strip())
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("inspect.yaml energies must be a file next to inspect.yaml")
    target = path.parent / relative
    if not target.is_file():
        raise ValueError(f"inspect.yaml energies file is missing: {name.strip()}")
    catalog = yaml.safe_load(target.read_text(encoding="utf-8"))
    if not isinstance(catalog, dict):
        raise ValueError("the energies file must be a mapping")
    return catalog


def _elements(raw: Any) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ValueError("the energies file elements must be a list")
    elements: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    for index, item in enumerate(raw):
        parsed, reason = _element(item)
        if parsed is None:
            label = str(item.get("label")) if isinstance(item, dict) else ""
            rejected.append({"label": label or f"entry {index + 1}", "reason": reason})
            continue
        elements.append(parsed)
    return elements, rejected


def _precrop(value: Any) -> dict[str, int]:
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise ValueError("inspect.yaml precrop must be a mapping")
    margins: dict[str, int] = {}
    for name in ("top", "left", "bottom", "right"):
        raw = value.get(name, 0)
        if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
            raise ValueError(f"inspect.yaml precrop {name} must be a non-negative integer")
        margins[name] = raw
    return margins


def _tags(raw: Any) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ValueError("inspect.yaml tags must be a list")
    tags: list[dict[str, str]] = []
    rejected: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        parsed, reason = _tag(item)
        if parsed is None:
            label = str(item.get("name")) if isinstance(item, dict) else ""
            rejected.append({"label": label or f"tag {index + 1}", "reason": reason})
            continue
        if parsed["name"] in seen:
            rejected.append({"label": parsed["name"], "reason": "a tag name is repeated"})
            continue
        seen.add(parsed["name"])
        tags.append(parsed)
    return tags, rejected


def _review(raw: Any) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ValueError("inspect.yaml review must be a list")
    sections: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        parsed, reason = _section(item)
        if parsed is None:
            label = str(item.get("name")) if isinstance(item, dict) else ""
            rejected.append({"label": label or f"review {index + 1}", "reason": reason})
            continue
        if parsed["name"] in seen:
            rejected.append({"label": parsed["name"], "reason": "a review section is repeated"})
            continue
        seen.add(parsed["name"])
        sections.append(parsed)
    return sections, rejected


def _section(item: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(item, dict):
        return None, "a review section must be a mapping"
    name = str(item.get("name") or "").strip()
    if not name:
        return None, "a review section needs a name"
    label = item.get("label") or ""
    if not isinstance(label, str) or not label.strip():
        return None, f"{name} needs a label"
    choice = str(item.get("choice") or "").strip()
    if choice not in {"one", "many"}:
        return None, f"{name} choice must be one or many"
    options, reason = _options(name, item.get("options"))
    if options is None:
        return None, reason
    return {"name": name, "label": label.strip(), "choice": choice, "options": options}, ""


def _options(section: str, raw: Any) -> tuple[list[dict[str, str]] | None, str]:
    if not isinstance(raw, list) or not raw:
        return None, f"{section} needs options"
    options: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            return None, f"{section} options must be mappings"
        name = str(item.get("name") or "").strip()
        label = item.get("label") or ""
        if not name or not isinstance(label, str) or not label.strip():
            return None, f"{section} options need a name and a label"
        if name in seen:
            return None, f"{section} repeats {name}"
        seen.add(name)
        options.append({"name": name, "label": label.strip()})
    return options, ""


def check_review(form: dict[str, Any], sections: dict[str, list[str]], note: str) -> dict[str, Any]:
    """Keep only choices declared in ``form``. ``one`` holds at most one option."""
    if not isinstance(note, str):
        raise ValueError("the note must be text")
    if len(note) > 4000:
        raise ValueError("the note is too long")
    spec = {item["name"]: item for item in form.get("review") or []}
    cleaned: dict[str, list[str]] = {}
    for name, chosen in sections.items():
        section = spec.get(name)
        if section is None:
            raise ValueError(f"{name} is not a review section")
        if not isinstance(chosen, list) or not all(isinstance(item, str) for item in chosen):
            raise ValueError(f"{name} choices must be names")
        allowed = {option["name"] for option in section["options"]}
        unknown = [item for item in chosen if item not in allowed]
        if unknown:
            raise ValueError(f"{name} has no choice {unknown[0]}")
        picked = list(dict.fromkeys(chosen))
        if section["choice"] == "one" and len(picked) > 1:
            raise ValueError(f"{name} takes one choice")
        cleaned[name] = picked
    return {"sections": cleaned, "note": note.strip()}


def _classes(raw: Any) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ValueError("inspect.yaml classes must be a list")
    classes: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        parsed, reason = _class(item)
        if parsed is None:
            label = str(item.get("name")) if isinstance(item, dict) else ""
            rejected.append({"label": label or f"class {index + 1}", "reason": reason})
            continue
        if parsed["name"] in seen:
            rejected.append({"label": parsed["name"], "reason": "a class name is repeated"})
            continue
        seen.add(parsed["name"])
        parsed["value"] = len(classes)
        classes.append(parsed)
    return classes, rejected


def _class(item: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(item, dict):
        return None, "a class must be a mapping"
    name = str(item.get("name") or "").strip()
    if not name:
        return None, "a class needs a name"
    label = item.get("label") or ""
    if not isinstance(label, str) or not label.strip():
        return None, f"{name} needs a label"
    return {"name": name, "label": label.strip()}, ""


def _element(item: Any) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(item, dict):
        return None, "an element must be a mapping"
    label = str(item.get("label") or "").strip()
    if not label:
        return None, "an element needs a label"
    energy = _positive(item.get("energy"))
    if energy is None:
        return None, f"{label} needs a positive energy"
    edge = item.get("edge")
    edge_value = None if edge in (None, "") else _positive(edge)
    if edge not in (None, "") and edge_value is None:
        return None, f"{label} has an edge that is not a positive energy"
    edge_label = str(item.get("edge_label") or "").strip()
    return {
        "label": label,
        "energy": energy,
        "edge": edge_value,
        "edge_label": edge_label,
    }, ""


def _tag(item: Any) -> tuple[dict[str, str] | None, str]:
    if not isinstance(item, dict):
        return None, "a tag must be a mapping"
    name = str(item.get("name") or "").strip()
    if not name:
        return None, "a tag needs a name"
    description = item.get("description") or ""
    if not isinstance(description, str):
        return None, f"{name} description must be text"
    return {"name": name, "description": description.strip()}, ""


def _positive(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if number <= 0:
        return None
    return number
