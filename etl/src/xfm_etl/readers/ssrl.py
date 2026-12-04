"""Per-row SSRL Xspress3 / NeXus rasters.

A scan is ``<scan>_<row>.hdf5`` for rows 1..N plus ``<scan>_MCA.hdf5``, all in one
directory whose name ends in ``_MCA``. The cube is ``entry/instrument/detector/data``
stacked as ``(y, x, channel)``. The file stores one spectrum per pixel (middle axis
length 1). Four Xspress3 channels are present only as ``CHANnSCAm`` attributes, and
this reader does not sum them. ``RingCurrent`` is not kept: it is stored as int8, which
cannot hold an SSRL ring current (~500 mA), and reads 0 in the files seen so far.

Rows are stacked in file order, frame 0 at column 0. They are not reversed: each row
restarts ``ImageCounter`` at 1, and the row files have no motor axis that would show
a snake raster.

The spectrum dataset is float64. ``<scan>_MCA.hdf5`` ``main/mcadata`` is
``trunc(spectra)`` as int64 and is checked, not substituted. No dead-time
correction, normalisation, or fitting is applied.

``TIMESTAMP`` is an areaDetector host time on the EPICS epoch (1990-01-01). The
scan date is that instant for the first frame. Incident energy is not in the
row files. It is the number in the directory name, in eV (``RB_10500_MCA`` is
10.5 keV), and is stored as ``energy_kev``. The emission energy of MCA channel
``n`` is ``offset_ev + n * gain_ev``. Those two numbers are the Xspress3
calibration in SMAK's ``seed_config.cfg`` (PyMca ``zero`` and ``gain``, keV),
the one that places each K line inside the ROI window stored on these files.
Dwell, step, beam size, operator, and beamline are not in these files and stay
empty. ``study`` stays empty; the pre-ingest converter sets it from the collection.
"""

from __future__ import annotations

import datetime
import re
from pathlib import Path

import h5py
import numpy as np

from xfm_etl.model import RawScan, ScanMeta

# Seconds between the Unix epoch and the EPICS epoch (1990-01-01 UTC).
EPICS_TO_UNIX = 631152000

PATTERNS = ("*_MCA/*.hdf5",)

_ROW = re.compile(r"^(?P<scan>.+)_(?P<row>\d+)\.hdf5$")
_STACK = re.compile(r"^(?P<scan>.+)_MCA\.hdf5$")
# The collection directory is ``<name>_<eV>_MCA``. SMAK stores the same number
# as ``main`` @energy, in eV. A name without that number leaves energy empty.
_ENERGY_DIR = re.compile(r"_(\d+(?:\.\d+)?)_MCA$")
_SCA = re.compile(r"^CHAN\d+SCA\d+$")
# SMAK pyMcaConfigs/seed_config.cfg [detector], stored by PyMca in keV.
# Channel n emits at (zero + n * gain) keV. The same scale sits in the ROI
# windows of the row files (Fe Kα 6404 eV is channel 553, inside 537–577).
_PYMCA_ZERO_KEV = -0.1384532000883591
_PYMCA_GAIN_KEV = 0.011837074625792388

_DATA = "entry/instrument/detector/data"
_DETECTOR_ATTRS = "entry/instrument/detector/NDAttributes"
_TIMESTAMP = "entry/instrument/detector/NDAttributes/TIMESTAMP"


def group(paths: list[Path]) -> list[list[Path]]:
    """Groups that contain every row from 1..N and the ``_MCA`` stack."""
    rows: dict[Path, dict[int, Path]] = {}
    stacks: dict[Path, Path] = {}
    for path in paths:
        stack = _STACK.match(path.name)
        if stack is not None:
            stacks[path.parent / stack.group("scan")] = path
            continue
        row = _ROW.match(path.name)
        if row is None:
            continue
        key = path.parent / row.group("scan")
        rows.setdefault(key, {})[int(row.group("row"))] = path
    groups: list[list[Path]] = []
    for key in sorted(set(rows) | set(stacks), key=str):
        found = rows.get(key, {})
        stack_path = stacks.get(key)
        if stack_path is None or not found or not _complete(found, stack_path):
            continue
        last = max(found)
        groups.append([found[index] for index in range(1, last + 1)] + [stack_path])
    return groups


def read(paths: list[Path], **options: object) -> list[RawScan]:
    """Load each complete group. ``options`` is unused."""
    del options
    found = group(list(paths))
    if not found:
        names = ", ".join(path.name for path in list(paths)[:4])
        raise ValueError(f"no complete SSRL scan among {names}")
    return [_read_group(item) for item in found]


def _complete(rows: dict[int, Path], stack_path: Path) -> bool:
    """True when rows are 1..N with no gaps and the stack has N times the row width."""
    last = max(rows)
    if set(rows) != set(range(1, last + 1)):
        return False
    try:
        with h5py.File(stack_path, "r") as handle:
            n_pixels = int(handle["main/mcadata"].shape[0])
        with h5py.File(rows[1], "r") as handle:
            width = int(handle[_DATA].shape[0])
    except (OSError, KeyError, IndexError):
        return False
    return last * width == n_pixels


def _read_group(files: list[Path]) -> RawScan:
    rows, stack_path = files[:-1], files[-1]
    first = _dataset(rows[0], _DATA)
    if first.ndim != 3 or first.shape[1] != 1:
        raise ValueError(f"{rows[0]} data shape {first.shape} is not (x, 1, channel)")
    width, channels = int(first.shape[0]), int(first.shape[2])
    cube = np.empty((len(rows), width, channels), dtype=first.dtype)
    cube[0] = first[:, 0, :]
    scaler_names = _scaler_names(rows[0])
    scalers = {
        name: np.empty((len(rows), width), dtype=_scaler(rows[0], name).dtype)
        for name in scaler_names
    }
    for name in scaler_names:
        scalers[name][0] = _scaler(rows[0], name)
    for index, path in enumerate(rows[1:], start=1):
        spectra = _dataset(path, _DATA)
        if spectra.shape != first.shape or spectra.dtype != first.dtype:
            raise ValueError(
                f"{path} data shape {spectra.shape} {spectra.dtype} "
                f"!= {first.shape} {first.dtype}"
            )
        cube[index] = spectra[:, 0, :]
        for name in scaler_names:
            values = _scaler(path, name)
            if values.shape != (width,):
                raise ValueError(f"{path} scaler {name} shape {values.shape} != {(width,)}")
            scalers[name][index] = values
    _check_stack(stack_path, cube)
    name = _scan_name(rows[0])
    return RawScan(
        meta=ScanMeta(
            scan_name=name,
            sample_code=name,
            beamline="",
            experiment_date=_scan_date(rows[0]),
            energy_kev=_energy_kev(rows[0]),
            mca_offset_ev=_PYMCA_ZERO_KEV * 1000.0,
            mca_gain_ev=_PYMCA_GAIN_KEV * 1000.0,
            detector_model=_detector_model(rows[0]),
            reader="ssrl",
            raw_files=list(files),
        ),
        mca=cube,
        scalers=scalers,
    )


def _energy_kev(path: Path) -> float | None:
    match = _ENERGY_DIR.search(path.parent.name)
    if match is None:
        return None
    return float(match.group(1)) / 1000.0


def _scan_name(path: Path) -> str:
    match = _ROW.match(path.name)
    if match is None:
        raise ValueError(f"{path} is not an SSRL row file")
    return match.group("scan")


def _dataset(path: Path, name: str) -> np.ndarray:
    try:
        with h5py.File(path, "r") as handle:
            if name not in handle:
                raise ValueError(f"{path} has no {name}")
            return np.asarray(handle[name][()])
    except OSError as exc:
        raise ValueError(f"{path} is truncated or unreadable") from exc


def _scaler_names(path: Path) -> list[str]:
    try:
        with h5py.File(path, "r") as handle:
            names = [key for key in handle[_DETECTOR_ATTRS] if _SCA.match(key)]
    except OSError as exc:
        raise ValueError(f"{path} is truncated or unreadable") from exc
    return sorted(names)


def _scaler(path: Path, name: str) -> np.ndarray:
    values = _dataset(path, f"{_DETECTOR_ATTRS}/{name}")
    if values.ndim != 1:
        raise ValueError(f"{path} scaler {name} shape {values.shape} is not 1-D")
    return values


def _detector_model(path: Path) -> str:
    try:
        with h5py.File(path, "r") as handle:
            attrs = handle[_DETECTOR_ATTRS].attrs
            manufacturer = _text(attrs["Manufacturer"])
            model = _text(attrs["Model"])
    except OSError as exc:
        raise ValueError(f"{path} is truncated or unreadable") from exc
    except KeyError as exc:
        raise ValueError(f"{path} has no detector model") from exc
    return f"{manufacturer} {model}"


def _scan_date(path: Path) -> datetime.date:
    stamp = float(_dataset(path, _TIMESTAMP)[0])
    moment = datetime.datetime.fromtimestamp(stamp + EPICS_TO_UNIX, datetime.UTC)
    return moment.date()


def _check_stack(path: Path, cube: np.ndarray) -> None:
    height, width, channels = cube.shape
    try:
        with h5py.File(path, "r") as handle:
            if "main/mcadata" not in handle:
                raise ValueError(f"{path} has no main/mcadata")
            stored = handle["main/mcadata"]
            if stored.shape != (height * width, channels) or stored.dtype != np.int64:
                raise ValueError(
                    f"{path} mcadata shape {stored.shape} {stored.dtype} "
                    f"!= ({height * width}, {channels}) int64"
                )
            for index in range(height):
                row = stored[index * width : (index + 1) * width]
                if not np.array_equal(np.trunc(cube[index]).astype(np.int64), row):
                    raise ValueError(f"{path} mcadata is not trunc() of the row spectra")
    except OSError as exc:
        raise ValueError(f"{path} is truncated or unreadable") from exc


def _text(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode()
    return str(value)
