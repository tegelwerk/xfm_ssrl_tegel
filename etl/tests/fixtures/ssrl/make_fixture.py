"""Crop a real SSRL row set down to a few frames. Run from the repo root:

``uv run python etl/tests/fixtures/ssrl/make_fixture.py``

The source tree is only opened for reading.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import h5py
import numpy as np

DEFAULT_SOURCE = Path.home() / "Projects/XRF/Seeds/radAB/RB_10500_MCA"
HERE = Path(__file__).resolve().parent
FRAMES = 4
ROWS = (1, 2)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--dest", type=Path, default=HERE / "RB_10500_MCA")
    parser.add_argument("--frames", type=int, default=FRAMES)
    args = parser.parse_args()
    args.dest.mkdir(parents=True, exist_ok=True)
    cropped: list[np.ndarray] = []
    for row in ROWS:
        source = args.source / f"Radish_seedB_001_{row}.hdf5"
        target = args.dest / source.name
        with h5py.File(source, "r") as src, h5py.File(target, "w") as dst:
            _copy(src, dst, args.frames)
            cropped.append(np.asarray(src["entry/instrument/detector/data"][: args.frames, 0, :]))
        print(target, target.stat().st_size)
    stack = np.trunc(np.stack(cropped)).astype(np.int64).reshape(-1, cropped[0].shape[-1])
    stack_path = args.dest / "Radish_seedB_001_MCA.hdf5"
    with h5py.File(stack_path, "w") as handle:
        handle.create_dataset("main/mcadata", data=stack, compression="gzip")
    print(stack_path, stack_path.stat().st_size)


def _copy(src: h5py.Group, dst: h5py.Group, frames: int) -> None:
    for key, value in src.attrs.items():
        dst.attrs[key] = value
    for name, obj in src.items():
        if isinstance(obj, h5py.Group):
            _copy(obj, dst.create_group(name), frames)
            continue
        data = obj[()]
        if getattr(data, "shape", ()) and data.shape[0] > frames:
            data = data[:frames]
        dataset = dst.create_dataset(name, data=data)
        for key, value in obj.attrs.items():
            dataset.attrs[key] = value


if __name__ == "__main__":
    main()
