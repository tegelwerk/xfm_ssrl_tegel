"""Write a pulled scan as a local crate whose arrays proxy the source Tiled server."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tegel.core.client.data import DataClient
from tegel.xfm.dataserver import CRATE_PROFILE, METADATA, RECORD_FILE, REMOTE_PARTS

SCHEMA_ID = "https://w3id.org/tegel/xfm/raw"


def pull_crates(records: Path, client: DataClient, resource_ids: list[str]) -> list[str]:
    """Copy each scan's record and register its arrays as proxy parts. Returns the ids written."""
    written: list[str] = []
    for resource_id in resource_ids:
        found = client.get(resource_id)
        descriptor = client.data(resource_id)
        aims = _aims_leaf(client, resource_id, descriptor.parts)
        write_crate(
            records,
            resource_id=resource_id,
            name=found.name or resource_id,
            aims_leaf=aims,
            parts=_manifest_parts(client.base_url, resource_id, descriptor.parts),
        )
        written.append(resource_id)
    return written


def write_crate(
    records: Path,
    *,
    resource_id: str,
    name: str,
    aims_leaf: dict[str, Any],
    parts: list[dict[str, Any]],
) -> Path:
    """One directory the XFM extractor claims. Array bytes stay on the source server."""
    crate = records / resource_id
    crate.mkdir(parents=True, exist_ok=True)
    (crate / RECORD_FILE).write_text(json.dumps(aims_leaf), encoding="utf-8")
    (crate / REMOTE_PARTS).write_text(json.dumps({"parts": parts}), encoding="utf-8")
    (crate / METADATA).write_text(
        json.dumps(_ro_crate(resource_id, name)),
        encoding="utf-8",
    )
    return crate


def search_fields(
    schema_path: Path, schema_id: str | None, names: list[str]
) -> list[dict[str, str]]:
    """Labels for ``names`` from the XFM LinkML schema when that is the server's schema."""
    descriptions = _descriptions(schema_path) if schema_id == SCHEMA_ID else {}
    return [{"name": name, "label": descriptions.get(name, name)} for name in names]


def _aims_leaf(client: DataClient, resource_id: str, parts: list[Any]) -> dict[str, Any]:
    found = next((part for part in parts if part.name == "aims-leaf"), None)
    if found is None:
        raise ValueError(f"{resource_id} has no aims-leaf part")
    payload = json.loads(client.read_bytes(resource_id, found))
    if not isinstance(payload, dict):
        raise ValueError(f"{resource_id} aims-leaf is not a JSON object")
    return payload


def _manifest_parts(origin: str, resource_id: str, parts: list[Any]) -> list[dict[str, Any]]:
    base = origin.rstrip("/")
    written: list[dict[str, Any]] = []
    for part in parts:
        if getattr(part.family, "value", part.family) != "array":
            continue
        written.append(
            {
                "name": part.name,
                "shape": part.shape,
                "data_type": part.data_type,
                "designated": bool(part.designated),
                "title": part.title,
                "asset_uri": f"{base}/api/v1/metadata/{resource_id}/{part.name}",
            }
        )
    return written


def _ro_crate(resource_id: str, name: str) -> dict[str, Any]:
    return {
        "@context": "https://w3id.org/ro/crate/1.1/context",
        "@graph": [
            {
                "@id": METADATA,
                "@type": "CreativeWork",
                "conformsTo": [
                    {"@id": "https://w3id.org/ro/crate/1.1"},
                    {"@id": CRATE_PROFILE},
                ],
                "about": {"@id": "./"},
            },
            {
                "@id": "./",
                "@type": "Dataset",
                "identifier": resource_id,
                "name": name,
            },
        ],
    }


def _descriptions(schema_path: Path) -> dict[str, str]:
    import yaml

    if not schema_path.is_file():
        return {}
    schema = yaml.safe_load(schema_path.read_text(encoding="utf-8"))
    attributes = schema["classes"]["XfmRawScan"]["attributes"]
    labels: dict[str, str] = {}
    for name, slot in attributes.items():
        description = slot.get("description") if isinstance(slot, dict) else None
        labels[name] = description if isinstance(description, str) and description else name
    return labels
