"""Which scans belong to which project.

A scan may belong to several projects. Inside one project it belongs to a
single subproject, named by the path of record names from the project root.
Assignments live beside the project documents so a catalog rebuild keeps them.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class AssignmentStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def visible(self, projects: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        """Placements in active projects, keyed by scan id."""
        active = {item["id"]: item for item in projects if item.get("active")}
        shown: dict[str, list[dict[str, Any]]] = {}
        for scan_id, links in self._read().items():
            places = [_place(link, active) for link in links]
            places = [place for place in places if place is not None]
            if places:
                shown[scan_id] = places
        return shown

    def assign(self, ids: list[str], project: dict[str, Any], path: list[str]) -> None:
        """Put each scan on this subproject, replacing any earlier one in the project."""
        cleaned = [str(part).strip() for part in path]
        if not cleaned or any(not part for part in cleaned):
            raise ValueError("a subproject is required")
        if not _contains(project.get("subprojects") or [], cleaned):
            raise ValueError("unknown subproject")
        current = self._read()
        link = {"project_id": project["id"], "path": cleaned}
        for scan_id in ids:
            others = [
                item for item in current.get(scan_id, []) if item.get("project_id") != project["id"]
            ]
            current[scan_id] = others + [link]
        self._write(current)

    def remove(self, ids: list[str], project_id: str) -> None:
        """Drop one project's assignment from each scan. Other projects stay."""
        project_id = project_id.strip()
        if not project_id:
            raise ValueError("a project is required")
        current = self._read()
        for scan_id in ids:
            links = [
                item for item in current.get(scan_id, []) if item.get("project_id") != project_id
            ]
            if links:
                current[scan_id] = links
            else:
                current.pop(scan_id, None)
        self._write(current)

    def _read(self) -> dict[str, list[dict[str, Any]]]:
        if not self.path.is_file():
            return {}
        document = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(document, dict):
            return {}
        return {
            str(scan_id): [item for item in links if isinstance(item, dict)]
            for scan_id, links in document.items()
            if isinstance(links, list)
        }

    def _write(self, document: dict[str, list[dict[str, Any]]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
        temporary.replace(self.path)


def _place(link: dict[str, Any], active: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    project = active.get(str(link.get("project_id") or ""))
    path = [str(part) for part in link.get("path") or [] if str(part).strip()]
    if project is None or not path:
        return None
    return {
        "project_id": project["id"],
        "project": project["name"],
        "path": path,
        "subproject": " / ".join(path),
    }


def _contains(nodes: list[Any], path: list[str]) -> bool:
    name, *rest = path
    for node in nodes:
        if not isinstance(node, dict) or node.get("name") != name:
            continue
        if not rest:
            return True
        return _contains(node.get("subprojects") or [], rest)
    return False
