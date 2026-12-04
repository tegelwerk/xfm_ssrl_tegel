"""The SSRL reader against a cropped real scan, written by the pre-ingest ETL."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import h5py
import numpy as np
import pytest
import zarr

from xfm_etl.readers import get
from xfm_etl.write import write_scan

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ssrl" / "RB_10500_MCA"


def _files() -> list[Path]:
    return sorted(FIXTURE.glob("*.hdf5"))


def test_shapes_dtypes_and_axis_order() -> None:
    scan = get("ssrl").read(_files())[0]
    assert scan.mca.shape == (2, 4, 2048)
    assert scan.mca.dtype == np.float64
    with h5py.File(FIXTURE / "Radish_seedB_001_1.hdf5", "r") as handle:
        row = handle["entry/instrument/detector/data"][:, 0, :]
    np.testing.assert_array_equal(scan.mca[0], row)
    with h5py.File(FIXTURE / "Radish_seedB_001_2.hdf5", "r") as handle:
        second = handle["entry/instrument/detector/data"][:, 0, :]
    np.testing.assert_array_equal(scan.mca[1, 0], second[0])
    np.testing.assert_array_equal(scan.mca[1, -1], second[-1])


def test_scaler_shapes_match_the_map() -> None:
    scan = get("ssrl").read(_files())[0]
    assert scan.scalers["RingCurrent"].shape == (2, 4)
    assert scan.scalers["CHAN1SCA0"].shape == (2, 4)
    assert "CHAN1ROI1" not in scan.scalers


def test_metadata_matches_the_file() -> None:
    meta = get("ssrl").read(_files())[0].meta
    assert meta.reader == "ssrl"
    assert meta.study is None
    assert meta.scan_name == "Radish_seedB_001"
    assert meta.sample_code == "Radish_seedB_001"
    assert meta.detector_model == "Quantum Detectors Xspress3"
    assert meta.experiment_date == date(2023, 8, 21)
    assert meta.energy_kev is None
    assert meta.dwell_time_ms is None
    assert meta.step_size_um is None
    assert meta.mca_offset_ev is None
    assert meta.mca_gain_ev is None
    assert meta.operator is None
    assert meta.beamline == ""
    assert len(meta.raw_files) == 3


def test_group_withholds_an_incomplete_scan() -> None:
    paths = [path for path in _files() if path.name != "Radish_seedB_001_2.hdf5"]
    assert get("ssrl").group(paths) == []


def test_patterns_ignore_non_scan_files(tmp_path: Path) -> None:
    folder = tmp_path / "RB_10500_MCA"
    folder.mkdir()
    (folder / "thumb.jpeg").write_bytes(b"\xff\xd8")
    (tmp_path / "Radish_seedB_img_out_001.hdf5").write_bytes(b"derived")
    found = [
        path
        for pattern in get("ssrl").patterns
        for path in tmp_path.rglob(pattern)
        if path.is_file()
    ]
    assert found == []
    names = {
        path.name
        for pattern in get("ssrl").patterns
        for path in FIXTURE.parent.rglob(pattern)
        if path.is_file()
    }
    assert names == {
        "Radish_seedB_001_1.hdf5",
        "Radish_seedB_001_2.hdf5",
        "Radish_seedB_001_MCA.hdf5",
    }


def test_truncated_file_raises(tmp_path: Path) -> None:
    target = tmp_path / "RB_10500_MCA"
    target.mkdir()
    for path in _files():
        data = path.read_bytes()
        if path.name.endswith("_1.hdf5"):
            data = data[:64]
        (target / path.name).write_bytes(data)
    with pytest.raises(ValueError, match="Radish_seedB_001_1.hdf5"):
        get("ssrl").read(sorted(target.glob("*.hdf5")))


def test_write_scan_keeps_the_cube(tmp_path: Path) -> None:
    scan = get("ssrl").read(_files())[0]
    crate = write_scan(scan, tmp_path, layout="flat")
    group = zarr.open_group(crate / "scan.ome.zarr", mode="r")
    assert group["0"].shape == (2048, 2, 4)
    assert group["0"].dtype == np.dtype("float64")
    assert np.array_equal(group["0"][:, 0, 0], scan.mca[0, 0])
    assert group["scalers/CHAN1SCA0"].shape == (2, 4)
    assert (crate / "aims-leaf.json").is_file()
    assert (crate / "ro-crate-metadata.json").is_file()
