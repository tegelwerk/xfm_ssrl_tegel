"""The produced scan zarr, as named in ``schemas/xfm/raw.yaml``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

_PLACEHOLDER = ("{level}", "{name}")


def load_zarr(schema_path: Path) -> dict[str, Any]:
    """The zarr file and the assembled arrays that can be picked from it.

    Exactly one array is designated. Its ``part`` is a concrete server name.
    """
    spec = yaml.safe_load(schema_path.read_text(encoding="utf-8"))
    classes = spec.get("classes") or {}
    if "ScanZarr" not in classes or "ZarrArray" not in classes:
        raise ValueError("raw.yaml needs classes ScanZarr and ZarrArray")
    zarr = spec.get("zarr")
    if not isinstance(zarr, dict):
        raise ValueError("raw.yaml needs a zarr descriptor")
    path = str(zarr.get("path") or "").strip()
    encoding = str(zarr.get("encoding_format") or "").strip()
    if not path or not encoding:
        raise ValueError("zarr needs a path and an encoding_format")
    arrays = [_array(item) for item in zarr.get("arrays") or []]
    if not arrays:
        raise ValueError("zarr needs its assembled arrays")
    names = [item["name"] for item in arrays]
    if len(names) != len(set(names)):
        raise ValueError("zarr array names must be unique")
    designated = [item for item in arrays if item["designated"]]
    if len(designated) != 1:
        raise ValueError("zarr needs exactly one designated array")
    if any(token in designated[0]["part"] for token in _PLACEHOLDER):
        raise ValueError("the designated array needs a concrete part name")
    return {
        "path": path,
        "encoding_format": encoding,
        "arrays": arrays,
        "designated_part": designated[0]["part"],
    }


def array_path(part_name: str, zarr: dict[str, Any]) -> str | None:
    """Path of ``part_name`` inside the zarr, when it is one of the assembled arrays."""
    for array in zarr["arrays"]:
        part = array["part"]
        if "{" not in part and part == part_name:
            return array["path"]
        if part == "mca-{level}" and part_name.startswith("mca-"):
            level = part_name.removeprefix("mca-")
            if level.isdigit():
                return level
    named = {array["part"] for array in zarr["arrays"] if "{" not in array["part"]}
    scaler = next((array for array in zarr["arrays"] if array["part"] == "{name}"), None)
    if scaler is not None and part_name not in named and not part_name.startswith("mca-"):
        return f"scalers/{part_name}"
    return None


def _array(item: Any) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise ValueError("a zarr array must be a mapping")
    name = str(item.get("name") or "").strip()
    path = str(item.get("path") or "").strip()
    part = str(item.get("part") or "").strip()
    role = str(item.get("role") or "").strip()
    if not name or not path or not part or not role:
        raise ValueError(f"zarr array {name or '?'} needs a name, path, part, and role")
    return {
        "name": name,
        "path": path,
        "part": part,
        "role": role,
        "designated": bool(item.get("designated", False)),
    }
