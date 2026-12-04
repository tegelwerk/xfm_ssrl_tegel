"""LDA from two lassos, stored as a named row and a label mask."""

from pathlib import Path

import numpy as np
import pytest
import zarr

from tegel.core.contracts.resources import Resource
from tegel.xfm.dataserver import RawScanReader
from tegel.xfm.library.masker import (
    RemoteCube,
    classify,
    crate_path,
    fit_lda,
    list_classifiers,
    load_classifier,
    open_scan_cube,
    product_root,
    write_classifier,
    write_mask,
)

CLASSES = ["background", "foreground"]


def _cube() -> np.ndarray:
    data = np.zeros((4, 6, 8), dtype=np.float64)
    data[1, :, 4:] = 8
    data[2, :, :4] = 3
    return data


def _box(name: str, col: int, width: int) -> dict:
    points = [
        {"row": 0, "col": col},
        {"row": 0, "col": col + width - 1},
        {"row": 5, "col": col + width - 1},
        {"row": 5, "col": col},
    ]
    return {"class": name, "points": points}


def _regions() -> list[dict]:
    return [_box("background", 0, 4), _box("foreground", 4, 4)]


def test_lda_scores_the_foreground_higher() -> None:
    fitted = classify(_cube(), _regions(), CLASSES)
    assert fitted["score"].shape == (6, 8)
    assert fitted["score"][:, 6].mean() > fitted["threshold"]
    assert fitted["score"][:, 1].mean() < fitted["threshold"]
    assert fitted["weights"].shape == (4,)


def test_a_third_class_is_rejected() -> None:
    with pytest.raises(ValueError, match="exactly two"):
        classify(_cube(), _regions(), ["background", "foreground", "edge"])


def test_the_direction_survives_a_round_trip(tmp_path: Path) -> None:
    image = tmp_path / "xfm_scan" / "scan.ome.zarr"
    zarr.open_group(image, mode="w", zarr_format=3)
    background = np.zeros((5, 3))
    foreground = np.zeros((5, 3))
    foreground[:, 0] = 4
    weights, intercept, threshold = fit_lda(background, foreground)
    slug = write_classifier(
        image, "Seed foreground", weights, intercept, threshold, CLASSES, sigma=1.5, dilate=2,
    )
    loaded = load_classifier(image, slug)
    assert loaded["name"] == "Seed foreground"
    assert np.allclose(loaded["weights"], weights)
    assert loaded["threshold"] == pytest.approx(threshold)
    assert loaded["sigma"] == pytest.approx(1.5)
    assert loaded["dilate"] == 2
    listed = list_classifiers(tmp_path)
    assert listed[0]["slug"] == slug
    assert listed[0]["scan_id"] == "xfm_scan"
    assert listed[0]["channels"] == 3


def test_the_mask_keeps_the_skipped_column(tmp_path: Path) -> None:
    image = tmp_path / "scan.ome.zarr"
    zarr.open_group(image, mode="w", zarr_format=3)
    labels = np.zeros((2, 3), dtype=np.uint8)
    labels[:, 2] = 1
    write_mask(image, labels, top=0, left=1, full_height=2, full_width=4)
    stored = np.asarray(zarr.open_array(image / "masks" / "mask"))
    assert stored.shape == (2, 4)
    assert stored[:, 0].tolist() == [0, 0]
    assert stored[:, 3].tolist() == [1, 1]


def test_the_reader_lists_the_mask_and_the_classifier(tmp_path: Path) -> None:
    image = tmp_path / "scan.ome.zarr"
    zarr.open_group(image, mode="w", zarr_format=3)
    write_classifier(image, "basic", np.ones(3), 0.0, 1.5, CLASSES)
    write_mask(image, np.zeros((2, 2), dtype=np.uint8), top=0, left=0, full_height=2, full_width=2)
    record = tmp_path / "ro-crate-metadata.json"
    record.write_text("{}", encoding="utf-8")
    resource = Resource(
        id="xfm_test",
        uri="urn:x",
        type="xfm.raw_scan",
        type_version="1",
        metadata={},
        payload_uri=record.resolve().as_uri(),
    )
    names = {part.name for part in RawScanReader().describe(resource).parts}
    assert "basic" in names
    assert "mask" in names


def test_cube_path_rejects_a_traversal(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not usable"):
        crate_path(tmp_path, "../other")


def test_a_proxy_cube_trains_from_slices(tmp_path: Path) -> None:
    data = _cube()
    crate = tmp_path / "xfm_scan"
    crate.mkdir()
    (crate / "remote-parts.json").write_text(
        '{"parts":[{"name":"mca-0","shape":[4,6,8],"data_type":"<f8"}]}',
        encoding="utf-8",
    )

    def fetch(expr: str) -> bytes:
        _colon, rows, cols = expr.split(",")
        y0, y1 = (int(item) for item in rows.split(":"))
        x0, x1 = (int(item) for item in cols.split(":"))
        return np.ascontiguousarray(data[:, y0:y1, x0:x1]).tobytes()

    cube = open_scan_cube(crate, fetch)
    assert isinstance(cube, RemoteCube)
    assert product_root(crate) == crate
    fitted = classify(cube, _regions(), CLASSES)
    assert fitted["score"][:, 6].mean() > fitted["threshold"]
    slug = write_classifier(
        product_root(crate), "Seed", fitted["weights"], fitted["intercept"], fitted["threshold"],
        CLASSES,
    )
    assert (crate / "classifiers" / slug / "zarr.json").is_file()
    assert not (crate / "zarr.json").exists()
    assert list_classifiers(tmp_path)[0]["scan_id"] == "xfm_scan"
