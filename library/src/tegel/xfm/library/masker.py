"""Two-class LDA masks for one scan cube.

The stored classifier is one row, ``[weight..., intercept]``. A spectrum scores
as ``weight · spectrum + intercept``. Scipy solves the regularized Fisher system.
"""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import scipy.linalg
import zarr

IMAGE = "scan.ome.zarr"
CUBE = "0"


def classify(
    cube: Any,
    regions: list[dict[str, Any]],
    class_names: list[str],
    *,
    top: int = 0,
    left: int = 0,
    bottom: int = 0,
    right: int = 0,
) -> dict[str, Any]:
    """Fit on the lasso pixels and score the displayed window.

    ``cube`` is the ``(c, y, x)`` array. Region points are display pixels.
    """
    if len(class_names) != 2:
        raise ValueError("the masker needs exactly two classes")
    channels, full_h, full_w = (int(size) for size in cube.shape)
    height = full_h - top - bottom
    width = full_w - left - right
    if height < 1 or width < 1:
        raise ValueError("the display crop removes the whole map")
    labels = rasterize(height, width, regions, class_names)
    samples = [_samples(cube, labels, value, top, left) for value in (0, 1)]
    for name, block in zip(class_names, samples, strict=True):
        if block.shape[0] < 2:
            raise ValueError(f"{name} needs a lasso with pixels inside")
    weights, intercept, threshold = fit_lda(samples[0], samples[1])
    score = score_window(cube, weights, intercept, top, left, height, width)
    return {
        "height": height,
        "width": width,
        "weights": weights,
        "intercept": intercept,
        "threshold": threshold,
        "classes": list(class_names),
        "score": score,
    }


def rasterize(
    height: int,
    width: int,
    regions: list[dict[str, Any]],
    class_names: list[str],
) -> np.ndarray:
    """Display-pixel labels. ``-1`` is unlabeled. Later regions replace earlier ones."""
    labels = np.full((height, width), -1, dtype=np.int16)
    index = {name: value for value, name in enumerate(class_names)}
    for region in regions:
        name = str(region.get("class") or region.get("name") or "")
        if name not in index:
            raise ValueError(f"{name or 'a region'} is not a mask class")
        raw = region.get("points") or []
        points = [(float(point["col"]), float(point["row"])) for point in raw]
        if len(points) < 3:
            continue
        value = index[name]
        for col, row in points:
            y, x = int(np.floor(row)), int(np.floor(col))
            if 0 <= y < height and 0 <= x < width:
                labels[y, x] = value
        min_x = max(0, int(np.floor(min(point[0] for point in points))))
        max_x = min(width - 1, int(np.floor(max(point[0] for point in points))))
        min_y = max(0, int(np.floor(min(point[1] for point in points))))
        max_y = min(height - 1, int(np.floor(max(point[1] for point in points))))
        for row in range(min_y, max_y + 1):
            for col in range(min_x, max_x + 1):
                if _contains(points, col + 0.5, row + 0.5):
                    labels[row, col] = value
    return labels


def fit_lda(background: np.ndarray, foreground: np.ndarray) -> tuple[np.ndarray, float, float]:
    """Fisher direction. Foreground is the high side. Threshold is the midpoint."""
    mean0 = background.mean(axis=0)
    mean1 = foreground.mean(axis=0)
    diff = mean1 - mean0
    cov = _pooled(background - mean0, foreground - mean1)
    mean_var = float(np.mean(np.diag(cov)))
    lam = 0.05 * mean_var if mean_var > 0 else 1e-6
    eye = np.eye(cov.shape[0])
    weights = scipy.linalg.solve(cov + lam * eye, diff, assume_a="pos")
    if float(weights @ diff) < 0:
        weights = -weights
    low = float(weights @ mean0)
    high = float(weights @ mean1)
    return weights.astype(np.float64), 0.0, 0.5 * (low + high)


def score_window(
    cube: Any,
    weights: np.ndarray,
    intercept: float,
    top: int,
    left: int,
    height: int,
    width: int,
) -> np.ndarray:
    score = np.empty((height, width), dtype=np.float32)
    vector = np.asarray(weights, dtype=np.float64)
    start = 0
    while start < height:
        stop = min(height, start + 16)
        block = _window(cube, top + start, top + stop, left, left + width)
        score[start:stop] = np.tensordot(block, vector, axes=(0, 0)) + intercept
        start = stop
    return score


def write_classifier(
    image: Path,
    name: str,
    weights: np.ndarray,
    intercept: float,
    threshold: float,
    classes: list[str],
    *,
    sigma: float = 1.0,
    dilate: int = 0,
) -> str:
    """Write ``classifiers/{slug}`` as one LDA row plus the steps that follow it."""
    slug = _slug(name)
    if not slug:
        raise ValueError("the classifier needs a name")
    if sigma < 0:
        raise ValueError("sigma cannot be negative")
    if dilate < 0:
        raise ValueError("dilation count cannot be negative")
    _replace(image / "classifiers" / slug)
    group = zarr.open_group(image / "classifiers", mode="a")
    flat = np.asarray(weights, dtype=np.float64).reshape(-1)
    row = np.concatenate([flat, [float(intercept)]])
    array = group.create_array(
        slug, shape=row.shape, dtype="float64", dimension_names=("coefficient",),
    )
    array[...] = row
    array.attrs["name"] = name.strip()
    array.attrs["classes"] = list(classes)
    array.attrs["threshold"] = float(threshold)
    array.attrs["sigma"] = float(sigma)
    array.attrs["dilate"] = int(dilate)
    return slug


def write_mask(
    image: Path,
    labels: np.ndarray,
    *,
    top: int,
    left: int,
    full_height: int,
    full_width: int,
) -> None:
    """Place the display labels into ``masks/mask``. The skipped margin stays background."""
    full = np.zeros((full_height, full_width), dtype=np.uint8)
    height, width = labels.shape
    full[top : top + height, left : left + width] = np.asarray(labels, dtype=np.uint8)
    _replace(image / "masks" / "mask")
    group = zarr.open_group(image / "masks", mode="a")
    array = group.create_array(
        "mask", shape=full.shape, dtype="uint8", dimension_names=("y", "x"),
    )
    array[...] = full


def list_classifiers(records: Path) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if not records.is_dir():
        return found
    for crate in sorted(path for path in records.iterdir() if path.is_dir()):
        groups = [crate / IMAGE / "classifiers", crate / "classifiers"]
        seen: set[str] = set()
        for group in groups:
            if not group.is_dir():
                continue
            for path in sorted(group.iterdir()):
                if path.name in seen:
                    continue
                seen.add(path.name)
                found.extend(_one_classifier(crate.name, path))
    return found


def _one_classifier(scan_id: str, path: Path) -> list[dict[str, Any]]:
    if not path.is_dir() or not (path / "zarr.json").is_file():
        return []
    array = zarr.open_array(path, mode="r")
    row = np.asarray(array[...], dtype=np.float64).reshape(-1)
    if row.size < 2:
        return []
    attrs = dict(array.attrs)
    return [
        {
            "name": str(attrs.get("name") or path.name),
            "slug": path.name,
            "scan_id": scan_id,
            "classes": [str(name) for name in attrs.get("classes") or []],
            "channels": int(row.size - 1),
            **_sequence(attrs),
        }
    ]


def load_classifier(image: Path, slug: str) -> dict[str, Any]:
    path = image / "classifiers" / slug
    if not (path / "zarr.json").is_file():
        raise ValueError(f"no classifier {slug}")
    array = zarr.open_array(path, mode="r")
    row = np.asarray(array[...], dtype=np.float64).reshape(-1)
    attrs = dict(array.attrs)
    return {
        "name": str(attrs.get("name") or slug),
        "slug": slug,
        "weights": row[:-1],
        "intercept": float(row[-1]),
        "classes": [str(name) for name in attrs.get("classes") or []],
        **_sequence(attrs),
    }


def _sequence(attrs: dict[str, Any]) -> dict[str, float | int]:
    """Smooth, cutoff, then how many 3×3 foreground dilations follow the LDA score."""
    sigma = attrs.get("sigma")
    dilate = attrs.get("dilate")
    return {
        "threshold": float(attrs.get("threshold") or 0),
        "sigma": 1.0 if sigma is None else float(sigma),
        "dilate": 0 if dilate is None else int(dilate),
    }


def crate_path(records: Path, scan_id: str) -> Path:
    if not scan_id or scan_id in {".", ".."} or "/" in scan_id or "\\" in scan_id:
        raise ValueError("the scan id is not usable")
    crate = records / scan_id
    if not crate.is_dir():
        raise ValueError("this scan is not in the local library")
    return crate


def product_root(crate: Path) -> Path:
    """Where a classifier and mask are written.

    A copied cube keeps them inside its zarr. A pulled scan has no local cube,
    so they sit beside the crate and the reader lists them with the proxy parts.
    """
    image = crate / IMAGE
    if (image / CUBE / "zarr.json").is_file() or (image / "zarr.json").is_file():
        return image
    return crate


def open_scan_cube(crate: Path, fetch: Callable[[str], bytes] | None = None) -> Any:
    """The ``(c, y, x)`` cube, from a local zarr or from the source proxy."""
    image = crate / IMAGE
    if (image / CUBE / "zarr.json").is_file():
        return zarr.open_array(image / CUBE, mode="r")
    part = _mca_part(crate)
    if part is None or fetch is None:
        raise ValueError("this scan has no cube")
    shape = tuple(int(size) for size in part.get("shape") or [])
    if len(shape) != 3:
        raise ValueError("this scan has no cube")
    return RemoteCube(shape, str(part.get("data_type") or "<f8"), fetch)


class RemoteCube:
    """Rows of a proxied cube. ``fetch`` returns the raw bytes of one slice."""

    remote = True

    def __init__(
        self, shape: tuple[int, int, int], dtype: str, fetch: Callable[[str], bytes],
    ) -> None:
        self.shape = shape
        self._dtype = np.dtype(dtype)
        self._fetch = fetch

    def read(self, y0: int, y1: int, x0: int, x1: int) -> np.ndarray:
        raw = self._fetch(f":,{y0}:{y1},{x0}:{x1}")
        count = self.shape[0] * (y1 - y0) * (x1 - x0)
        if len(raw) != count * self._dtype.itemsize:
            raise ValueError("the cube slice came back the wrong size")
        values = np.frombuffer(raw, dtype=self._dtype, count=count)
        return np.asarray(values, dtype=np.float64).reshape(self.shape[0], y1 - y0, x1 - x0)


def _samples(cube: Any, labels: np.ndarray, value: int, top: int, left: int) -> np.ndarray:
    rows, cols = np.where(labels == value)
    if rows.size == 0:
        return np.zeros((0, int(cube.shape[0])), dtype=np.float64)
    taken: list[np.ndarray] = []
    for row in np.unique(rows):
        chosen = cols[rows == row]
        y = top + int(row)
        line = _window(cube, y, y + 1, left, left + labels.shape[1])
        taken.append(line[:, 0, chosen].T)
    return np.concatenate(taken, axis=0)


def _window(cube: Any, y0: int, y1: int, x0: int, x1: int) -> np.ndarray:
    if getattr(cube, "remote", False):
        return cube.read(y0, y1, x0, x1)
    return np.asarray(cube[:, y0:y1, x0:x1], dtype=np.float64)


def _mca_part(crate: Path) -> dict[str, Any] | None:
    path = crate / "remote-parts.json"
    if not path.is_file():
        return None
    try:
        body = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    for item in body.get("parts") or []:
        if isinstance(item, dict) and item.get("name") == "mca-0":
            return item
    return None


def _pooled(centered0: np.ndarray, centered1: np.ndarray) -> np.ndarray:
    denom = max(centered0.shape[0] + centered1.shape[0] - 2, 1)
    return (centered0.T @ centered0 + centered1.T @ centered1) / denom


def _contains(points: list[tuple[float, float]], x: float, y: float) -> bool:
    inside = False
    j = len(points) - 1
    for i, (xi, yi) in enumerate(points):
        xj, yj = points[j]
        if (yi > y) != (yj > y):
            cross = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < cross:
                inside = not inside
        j = i
    return inside


def _slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().casefold()).strip("-")
    return slug[:80]


def _replace(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.parent.mkdir(parents=True, exist_ok=True)
