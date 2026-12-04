"""Project definitions kept with the local catalog.

The scan catalog is rebuilt from scan crates whenever the local server starts,
so a project cannot be one of those records. Each project is a JSON document in
the local server directory, beside ``catalog.db``. The shape comes from
``projects.yaml``.
"""

from __future__ import annotations

import json
import re
import secrets
from pathlib import Path
from typing import Any

import yaml

_ID = re.compile(r"prj_[0-9a-f]{12}")


def load_project_form(path: Path) -> dict[str, Any]:
    """Items, plus the hierarchy that says how a project contains them.

    A hierarchy entry that names an unknown item is rejected. A nested list
    must use the same item as the project, so a subproject is another record.
    """
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict) or set(spec) != {"items", "hierarchy"}:
        raise ValueError("projects.yaml must define items and hierarchy")
    items = _items(spec["items"])
    return {"items": items, "hierarchy": _hierarchy(spec["hierarchy"], items)}


def _items(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or not raw:
        raise ValueError("items must name at least one item")
    return {str(name): _item(str(name), body) for name, body in raw.items()}


def _item(name: str, raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"{name} must be an item")
    label = str(raw.get("label", "")).strip()
    fields = raw.get("fields")
    if not label or not isinstance(fields, list) or not fields:
        raise ValueError(f"{name} needs a label and fields")
    parsed = []
    seen: set[str] = set()
    for field in fields:
        if not isinstance(field, dict):
            raise ValueError(f"{name} has a field without a unique name and label")
        field_name = str(field.get("name", "")).strip()
        field_label = str(field.get("label", "")).strip()
        if not field_name or not field_label or field_name in seen:
            raise ValueError(f"{name} has a field without a unique name and label")
        seen.add(field_name)
        parsed.append({"name": field_name, "label": field_label})
    return {"label": label, "fields": parsed}


def _hierarchy(raw: Any, items: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict) or "project" not in raw:
        raise ValueError("hierarchy must define project")
    project = raw["project"]
    if not isinstance(project, dict):
        raise ValueError("hierarchy.project must be a mapping")
    item_name = str(project.get("item", "")).strip()
    item = _require_item(item_name, items)
    if "name" not in {field["name"] for field in item["fields"]}:
        raise ValueError("the project item needs a name field")
    contains = []
    seen: set[str] = set()
    for slot in project.get("contains") or []:
        if not isinstance(slot, dict):
            raise ValueError("a hierarchy list must name an item")
        slot_name = str(slot.get("name", "")).strip()
        slot_item_name = str(slot.get("item", "")).strip()
        slot_item = _require_item(slot_item_name, items)
        if not slot_name or slot_name in seen:
            raise ValueError("each list in the hierarchy needs a unique name")
        seen.add(slot_name)
        nested = bool(slot.get("nested", False))
        if nested and slot_item_name != item_name:
            raise ValueError(f"{slot_name} can only nest {item_name}")
        label = str(slot.get("label") or slot_item["label"]).strip()
        contains.append(
            {
                "name": slot_name,
                "label": label,
                "item": slot_item_name,
                "nested": nested,
                "fields": slot_item["fields"],
            }
        )
    return {
        "project": {
            "label": str(project.get("label") or "Project").strip(),
            "item": item_name,
            "fields": item["fields"],
            "contains": contains,
        }
    }


def _require_item(name: str, items: dict[str, Any]) -> dict[str, Any]:
    if name not in items:
        raise ValueError(f"hierarchy names unknown item {name!r}")
    return items[name]


class ProjectStore:
    """JSON project documents in one directory."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)

    def remember_scheme(self, form: dict[str, Any]) -> None:
        """Keep the yaml scheme next to the documents."""
        path = self.directory / "scheme.json"
        path.write_text(json.dumps(form, indent=2) + "\n", encoding="utf-8")

    def search(self, query: str = "", *, active: bool | None = None) -> list[dict[str, Any]]:
        needle = query.strip().casefold()
        found = [item for item in self._read_all() if _matches(item, needle)]
        if active is not None:
            found = [item for item in found if bool(item.get("active")) is active]
        return sorted(found, key=lambda item: (item["name"].casefold(), item["id"]))

    def save(self, form: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
        """Insert or replace one project. A blank id mints a new one."""
        document = _document(form, body)
        identifier = str(body.get("id") or "").strip()
        if identifier:
            if not _ID.fullmatch(identifier) or not self._path(identifier).is_file():
                raise ValueError(f"Unknown project {identifier}")
        else:
            identifier = self._mint()
        document["id"] = identifier
        self._write(document)
        return document

    def set_active(self, project_id: str, active: bool) -> dict[str, Any]:
        path = self._path(project_id)
        if not _ID.fullmatch(project_id) or not path.is_file():
            raise ValueError(f"Unknown project {project_id}")
        document = json.loads(path.read_text(encoding="utf-8"))
        document["active"] = bool(active)
        self._write(document)
        return document

    def _mint(self) -> str:
        while True:
            identifier = "prj_" + secrets.token_hex(6)
            if not self._path(identifier).exists():
                return identifier

    def _read_all(self) -> list[dict[str, Any]]:
        documents = []
        for path in self.directory.glob("prj_*.json"):
            document = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(document, dict) and document.get("id"):
                documents.append(document)
        return documents

    def _path(self, project_id: str) -> Path:
        return self.directory / f"{project_id}.json"

    def _write(self, document: dict[str, Any]) -> None:
        path = self._path(document["id"])
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)


def _document(form: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    root = form["hierarchy"]["project"]
    project = {key: value.strip() for key, value in _texts(root["fields"], body).items()}
    if not project.get("name", "").strip():
        raise ValueError("name is required")
    document: dict[str, Any] = {**project, "active": bool(body.get("active"))}
    for slot in root["contains"]:
        values = body.get(slot["name"]) or []
        if not isinstance(values, list):
            raise ValueError(f"{slot['name']} must be a list")
        if slot["nested"]:
            document[slot["name"]] = _nested(slot, values)
        else:
            document[slot["name"]] = _rows(slot["fields"], values)
    return document


def _texts(fields: list[dict[str, str]], body: dict[str, Any]) -> dict[str, str]:
    return {field["name"]: str(body.get(field["name"]) or "") for field in fields}


def _rows(fields: list[dict[str, str]], items: list[Any]) -> list[dict[str, str]]:
    rows = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("a list entry must be an object")
        row = {field["name"]: str(item.get(field["name"]) or "").strip() for field in fields}
        if any(row.values()):
            rows.append(row)
    return rows


def _nested(slot: dict[str, Any], items: list[Any]) -> list[dict[str, Any]]:
    """A nested list holds the same item again under the same list name."""
    rows = []
    list_name = slot["name"]
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("a list entry must be an object")
        children = item.get(list_name) or []
        if not isinstance(children, list):
            raise ValueError(f"{list_name} must be a list")
        fields = slot["fields"]
        row = {field["name"]: str(item.get(field["name"]) or "").strip() for field in fields}
        nested = _nested(slot, children)
        if any(row.values()) or nested:
            row[list_name] = nested
            rows.append(row)
    return rows


def _matches(document: dict[str, Any], needle: str) -> bool:
    if not needle:
        return True
    return needle in " ".join(_chunks(document)).casefold()


def _chunks(document: dict[str, Any]) -> list[str]:
    chunks = [str(document.get("name", "")), str(document.get("description", ""))]
    for item in document.get("people") or []:
        chunks.extend(str(value) for value in item.values())
    for item in document.get("subprojects") or []:
        chunks.extend(_chunks(item))
    return chunks
