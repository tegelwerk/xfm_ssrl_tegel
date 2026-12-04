"""Write a pulled scan as a local crate whose arrays proxy the source Tiled server."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tegel.core.client.data import DataClient
from tegel.xfm.dataserver import CRATE_PROFILE, METADATA, RECORD_FILE, REMOTE_PARTS
from tegel.xfm.dataserver.zarrfile import array_path, load_zarr

SCHEMA = Path(__file__).resolve().parents[5] / "schemas" / "xfm" / "raw.yaml"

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
    zarr = load_zarr(SCHEMA)
    stored = _designate(parts, zarr["designated_part"])
    (crate / RECORD_FILE).write_text(json.dumps(aims_leaf), encoding="utf-8")
    (crate / REMOTE_PARTS).write_text(json.dumps({"parts": stored}), encoding="utf-8")
    (crate / METADATA).write_text(
        json.dumps(_ro_crate(resource_id, name, stored, zarr)),
        encoding="utf-8",
    )
    return crate


FIELD_TYPES = ("text", "date-range", "instrument")


def search_fields(
    schema_path: Path, schema_id: str | None, names: list[str]
) -> list[dict[str, str]]:
    """Labels for ``names`` from the XFM LinkML schema when that is the server's schema."""
    descriptions = _descriptions(schema_path) if schema_id == SCHEMA_ID else {}
    return [{"name": name, "label": descriptions.get(name, name)} for name in names]


def load_search_form(search_path: Path, schema_path: Path) -> list[dict[str, Any]]:
    """Search controls from ``search.yaml``. Each field's ``type`` is declared there.

    ``text`` is an exact server filter. ``date-range`` is applied to the hits.
    ``instrument`` is one control whose subclasses carry a facility and its beamlines.
    """
    import yaml

    spec = yaml.safe_load(search_path.read_text(encoding="utf-8"))
    schema = yaml.safe_load(schema_path.read_text(encoding="utf-8"))
    if spec.get("schema_id") != schema.get("id"):
        raise ValueError("search.yaml schema_id does not match the schema")
    declared = spec.get("types") or {}
    if not isinstance(declared, dict) or set(declared) != set(FIELD_TYPES):
        raise ValueError(f"search.yaml types must be {', '.join(FIELD_TYPES)}")
    attributes = schema["classes"]["XfmRawScan"]["attributes"]
    if "SsrlInstrument" not in schema["classes"]:
        raise ValueError("schema has no SsrlInstrument subclass")
    form: list[dict[str, Any]] = []
    for item in spec["fields"]:
        name = item["name"]
        field_type = item["type"]
        if field_type not in declared:
            raise ValueError(f"{name} has unknown type {field_type!r}")
        if field_type == "instrument":
            form.append(_instrument_field(item, attributes))
            continue
        if name not in attributes:
            raise ValueError(f"{name} is not an attribute of XfmRawScan")
        form.append({"name": name, "label": _label(attributes[name], name), "type": field_type})
    return form


def _instrument_field(item: dict[str, Any], attributes: dict[str, Any]) -> dict[str, Any]:
    if "facility" not in attributes or "beamline" not in attributes:
        raise ValueError("instrument search needs facility and beamline on the scan")
    subclasses: list[dict[str, Any]] = []
    for raw in item.get("subclasses") or []:
        name = str(raw.get("name") or "")
        facility = str(raw.get("facility") or "")
        beamlines = raw.get("beamline")
        if not name or not facility or not isinstance(beamlines, list) or not beamlines:
            raise ValueError(f"instrument subclass {name or '?'} needs a facility and beamlines")
        if not all(isinstance(value, str) and value for value in beamlines):
            raise ValueError(f"{name} beamlines must be strings")
        subclasses.append({"name": name, "facility": facility, "beamline": list(beamlines)})
    if not subclasses:
        raise ValueError("instrument needs at least one subclass")
    return {
        "name": item["name"],
        "label": "Instrument",
        "type": "instrument",
        "subclasses": subclasses,
    }


def _label(slot: Any, name: str) -> str:
    description = slot.get("description") if isinstance(slot, dict) else None
    if isinstance(description, str) and description:
        return description
    return name.replace("_", " ")


def _filter_names(form: list[dict[str, Any]]) -> tuple[set[str], set[str]]:
    exact: set[str] = set()
    ranges: set[str] = set()
    for item in form:
        if item["type"] == "text":
            exact.add(item["name"])
        elif item["type"] == "date-range":
            ranges.add(item["name"])
        elif item["type"] == "instrument":
            exact.update({"facility", "beamline"})
    return exact, ranges


def partition_search(
    form: list[dict[str, Any]], params: dict[str, str]
) -> tuple[dict[str, str], list[tuple[str, str | None, str | None]]]:
    """Split request parameters into exact source filters and date-range bounds."""
    exact_names, range_names = _filter_names(form)
    exact: dict[str, str] = {}
    bounds: dict[str, list[str | None]] = {name: [None, None] for name in range_names}
    for key, raw in params.items():
        value = raw.strip()
        if not value:
            continue
        if key in exact_names:
            exact[key] = value
            continue
        field, _, side = key.rpartition("_")
        if field in range_names and side in {"from", "to"}:
            bounds[field][0 if side == "from" else 1] = _iso_date(key, value)
            continue
        raise ValueError(f"Unknown search field {key}")
    ranges: list[tuple[str, str | None, str | None]] = []
    for name, (start, end) in bounds.items():
        if start is None and end is None:
            continue
        if start and end and start > end:
            raise ValueError(f"{name} starts after it ends")
        ranges.append((name, start, end))
    _check_instrument(form, exact)
    return exact, ranges


def _check_instrument(form: list[dict[str, Any]], exact: dict[str, str]) -> None:
    instrument = next((item for item in form if item["type"] == "instrument"), None)
    if instrument is None:
        return
    facility = exact.get("facility", "")
    beamline = exact.get("beamline", "")
    subclasses = instrument["subclasses"]
    chosen = next((item for item in subclasses if item["facility"] == facility), None)
    if facility and chosen is None:
        raise ValueError(f"{facility} is not an instrument subclass")
    allowed = chosen["beamline"] if chosen else [
        value for item in subclasses for value in item["beamline"]
    ]
    if beamline and beamline not in allowed:
        raise ValueError(f"{beamline} is not a beamline of {facility or 'the instrument'}")


def within_ranges(
    properties: dict[str, str], ranges: list[tuple[str, str | None, str | None]]
) -> bool:
    """True when every date property falls inside its inclusive bounds."""
    for name, start, end in ranges:
        value = properties.get(name) or ""
        if not value or (start and value < start) or (end and value > end):
            return False
    return True


def _iso_date(key: str, value: str) -> str:
    from datetime import date

    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise ValueError(f"{key} must be YYYY-MM-DD") from exc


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


def _designate(parts: list[dict[str, Any]], designated_part: str) -> list[dict[str, Any]]:
    """The schema's designated array is the only designated part in the crate."""
    stored: list[dict[str, Any]] = []
    for part in parts:
        item = dict(part)
        item["designated"] = item.get("name") == designated_part
        stored.append(item)
    return stored


def _ro_crate(
    resource_id: str, name: str, parts: list[dict[str, Any]], zarr: dict[str, Any]
) -> dict[str, Any]:
    """The crate points at the zarr, and each array points at its tiled URL."""
    zarr_id = f"{zarr['path']}/"
    arrays: list[dict[str, Any]] = []
    designated_id = ""
    for part in parts:
        relative = array_path(str(part.get("name") or ""), zarr)
        if relative is None or not part.get("asset_uri"):
            continue
        array_id = f"{zarr['path']}/{relative}"
        arrays.append(
            {
                "@id": array_id,
                "@type": "File",
                "name": part["name"],
                "encodingFormat": "application/x-tiled",
                "contentUrl": part["asset_uri"],
            }
        )
        if part.get("designated"):
            designated_id = array_id
    zarr_node: dict[str, Any] = {
        "@id": zarr_id,
        "@type": "Dataset",
        "name": "scan zarr",
        "encodingFormat": zarr["encoding_format"],
        "hasPart": [{"@id": array["@id"]} for array in arrays],
    }
    if designated_id:
        zarr_node["mainEntity"] = {"@id": designated_id}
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
                "hasPart": [{"@id": zarr_id}],
                "mainEntity": {"@id": zarr_id},
            },
            zarr_node,
            *arrays,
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
