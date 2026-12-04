"""Write a synthetic SSRL row set with the layout of the real per-row Xspress3 files.

``uv run python etl/tests/fixtures/ssrl/make_fixture.py``

No measured data goes in: spectra are Poisson counts on two Gaussian peaks plus a
flat background, divided by a dead-time-like factor so they are not integers, as in
the real files. Tree, dataset names, dtypes and attributes follow
``etl/docs/ssrl-format.md``.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import h5py
import numpy as np

HERE = Path(__file__).resolve().parent
SCAN = "synth_001"
ROWS = 2
FRAMES = 4
CHANNELS = 2048
# 2024-01-15T12:00:00Z on the EPICS epoch (1990-01-01).
TIMESTAMP0 = 1705320000.0 - 631152000.0
FRAME_S = 0.05


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dest", type=Path, default=HERE / "SYN_10500_MCA")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    args.dest.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(args.seed)
    rows = [_spectra(rng) for _ in range(ROWS)]
    for index, spectra in enumerate(rows, start=1):
        target = args.dest / f"{SCAN}_{index}.hdf5"
        _write_row(target, spectra, index, rng)
        print(target, target.stat().st_size)
    stack = np.trunc(np.concatenate(rows)).astype(np.int64)
    stack_path = args.dest / f"{SCAN}_MCA.hdf5"
    with h5py.File(stack_path, "w") as handle:
        handle.create_dataset("main/mcadata", data=stack, compression="gzip")
    print(stack_path, stack_path.stat().st_size)


def _spectra(rng: np.random.Generator) -> np.ndarray:
    channels = np.arange(CHANNELS)
    shape = 5.0 + 400.0 * np.exp(-0.5 * ((channels - 640) / 12.0) ** 2)
    shape += 150.0 * np.exp(-0.5 * ((channels - 870) / 14.0) ** 2)
    counts = rng.poisson(shape, size=(FRAMES, CHANNELS)).astype(np.float64)
    return counts / rng.uniform(0.9, 0.99, size=(FRAMES, 1))


def _write_row(path: Path, spectra: np.ndarray, row: int, rng: np.random.Generator) -> None:
    frames = spectra.shape[0]
    with h5py.File(path, "w") as handle:
        entry = handle.create_group("entry")
        entry.attrs["NX_class"] = "NXentry"
        instrument = entry.create_group("instrument")
        instrument.attrs["NX_class"] = "NXinstrument"
        ring = instrument.create_dataset(
            "NDAttributes/RingCurrent", data=np.zeros(frames, dtype=np.int8)
        )
        ring.attrs["description"] = np.bytes_(b"Ring Current")
        ring.attrs["source"] = np.bytes_(b"SR-DI-DCCT-01:SIGNAL")
        detector = instrument.create_group("detector")
        detector.attrs["NX_class"] = "NXdetector"
        data = detector.create_dataset("data", data=spectra[:, None, :])
        data.attrs["interpretation"] = "image"
        attrs = detector.create_group("NDAttributes")
        attrs.attrs["Manufacturer"] = "Quantum Detectors"
        attrs.attrs["Model"] = "Xspress3"
        attrs.attrs["hostname"] = "localhost.localdomain"
        start = TIMESTAMP0 + (row - 1) * frames * FRAME_S
        attrs.create_dataset("TIMESTAMP", data=start + FRAME_S * np.arange(frames))
        attrs.create_dataset("ImageCounter", data=np.arange(1, frames + 1, dtype=np.int32))
        total = spectra.sum(axis=1)
        for chan in range(1, 5):
            for sca in range(8):
                values = total * rng.uniform(400.0, 600.0) if sca == 0 else rng.uniform(0, 1e3, frames)
                attrs.create_dataset(f"CHAN{chan}SCA{sca}", data=values.astype(np.float64))
            attrs.create_dataset(f"CHAN{chan}ROI1", data=spectra[:, 620:660].sum(axis=1))
            attrs.create_dataset(f"CHAN{chan}ROI1LLM", data=np.full(frames, 620, dtype=np.int32))
            attrs.create_dataset(f"CHAN{chan}ROI1HLM", data=np.full(frames, 660, dtype=np.int32))
        entry.create_dataset("instrument/performance/timestamp", data=np.zeros((frames, 5)))


if __name__ == "__main__":
    main()
