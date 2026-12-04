# SSRL Seeds files

Raw tree: `~/Projects/XRF/Seeds` (read-only). Numbers below come from

```bash
.venv/bin/python scratch/inspect_ssrl.py
```

and from read-only `h5py` inspections of the same files (shapes, attributes, ROI windows, and the row-versus-stack comparison). Nothing in that tree was modified.

The reader implemented from this note reads **one family**: the per-row Xspress3 / NeXus spectra under `radAB/RB_10500_MCA/`. SMAK `mapdata` files are a second, already reduced product. They are documented here and are not scans for `ssrl`.

## 1. Inventory

344 files, about 8.4 GB:

| Suffix | Count | Bytes |
| --- | ---: | ---: |
| `.hdf5` | 330 | 4,474,588,178 |
| `.jpeg` | 12 | 28,772,598 |
| `.zip` | 2 | 4,503,424,884 |

Two top-level folders, `radAB` and `radGA`.

**One raw raster** lives in `radAB/RB_10500_MCA/`:

- 302 row files `Radish_seedB_001_<row>.hdf5`, rows 1 through 302, no gaps. 1,319,357,970 bytes.
- One stack `Radish_seedB_001_MCA.hdf5`, 57,988,000 bytes, gzip-compressed.

A scan is complete when those 302 row files and the stack are all present, every row has the same `data` shape, and `mcadata.shape[0] == n_rows * n_x`. `radGA` has no directory of this kind, so it has no raw cube in this tree.

Everything else is a derived product or an archive: SMAK `main/mapdata` maps (`*_process*`, energy-tagged maps, `workingfile1.hdf5`), optical `img_raw` / `img_out` volumes, JPEG previews (`*img_out*.jpeg`, `*outgs*`, `*outscaled*`), and `radAB.zip` / `radGA.zip`.

## 2. Container format

### 2.1 Per-row NeXus (areaDetector)

HDF5 with a NeXus-style tree. `Radish_seedB_001_1.hdf5` (4,368,735 bytes):

```
entry/                                          @NX_class = NXentry
  instrument/                                   @NX_class = NXinstrument
    NDAttributes/RingCurrent                    (239,) int8
        @description = Ring Current
        @source = SR-DI-DCCT-01:SIGNAL
    detector/                                   @NX_class = NXdetector
      data                                      (239, 1, 2048) float64
          @dim0 = frame number n
          @dim1 = NDArray Dim1
          @dim2 = NDArray Dim0
          @interpretation = image
      NDAttributes/                             @Manufacturer = Quantum Detectors
                                                @Model = Xspress3
                                                @hostname = localhost.localdomain
        TIMESTAMP                               (239,) float64   Host Timestamp
        ImageCounter                            (239,) int32     ARRAY_COUNTER, values 1..239
        CHAN{1..4}SCA{0..7}                     (239,) float64   XSP3_CHAN_SCA*
        CHAN{1..4}ROI{1..16}                    (239,) float64   window integrals
        CHAN{1..4}ROI{1..16}HLM/LLM             (239,) int32     constant window edges
    performance/timestamp                       (239, 5) float64
```

Every one of the 302 row files has `data` shape `(239, 1, 2048)`. There is no positioner, I0, dwell, energy, or MCA calibration dataset.

`TIMESTAMP` on row 1 starts at `1061426997.0861088`. AreaDetector host timestamps use the EPICS epoch (1990-01-01), which is 631,152,000 seconds after the Unix epoch. That value is `2023-08-21T00:49:57.086109+00:00`. The span of row 1 is 11.913 seconds over 238 intervals, about 50.05 ms per frame. The file does not store a dwell.

### 2.2 Integer stack

`Radish_seedB_001_MCA.hdf5`:

```
main/mcadata    (72178, 2048) int64    chunks (13, 256), gzip
```

`72178 = 302 * 239`. For rows 1, 2, 100, and 302, `mcadata` equals `numpy.trunc(data[:, 0, :]).astype(int64)`. The float spectra are not integers: the fractional part reaches 0.999997, so rounding is not the same operation. The stack is a truncated copy, not a second measurement.

### 2.3 SMAK maps

`main/mapdata` plus `xdata` and `ydata`, attributes `channels`, `comments`, `energy`, `isVert`, `labels`, `origin` (`USDC` or `USDCimage`). This is the SMAK / MAPS layout, not NeXus. `mapdata` is `float64`. `channels` counts the named labels; `mapdata` has two extra planes (for seed B, 25 labels and shape `(302, 239, 27)`).

Seed B at the folder energy, `Radish_seedB_10500_0_001.hdf5`:

- `energy = 10500.0` (eV, the same number SMAK stores for the other maps)
- labels: `I0 I1 I2 P.Ka S.Ka K.Ka Ca.Ka Ti.Ka Cr.Ka Mn.Ka Fe.Ka Co.Ka Ni.Ka Cu.Ka Zn.Ka As.Ka Br.Ka Sr.Ka Pb.Lb ICR OCR TIME I0ZEBRA I1ZEBRA LASER`
- `xdata` length 239, step `-0.01`, from 7.017 to 4.637
- `ydata` length 302, step `0.01`, from -5.6787 to -2.6687
- `isVert = 0`

The grid matches the raw raster. The axis unit is not stored. If the step is millimetres, 0.01 is 10 µm. That conversion is not applied.

Other maps in this tree:

| File | mapdata | energy |
| --- | --- | --- |
| `radAB/Radish_seedA_ME_2473_5_002.hdf5` (and 2474.4, 2476.0, 2481.2, 2482.6) | `(306, 237, 16)` | the energy in the name, eV |
| `radAB/Radish_seedA_ME_002_processA.hdf5` | `(306, 237, 20)` | 2482.6 |
| `radAB/Radish_seedA_ME_002_processA2.hdf5` | `(306, 237, 23)` | 2482.6 |
| `radAB/Radish_seedB_10500_0_001_process.hdf5` | `(302, 239, 32)` | 10500.0 |
| `radGA/Radish_seed_Germ_A_2473_5_001.hdf5` (and the other four energies) | `(336, 209, 16)` | the energy in the name |
| `radGA/Radish_seed_germ_A_10500_0_001.hdf5` | `(503, 334, 27)` | 10500.0 |
| `radGA/Radish_seed_Germ_A_001_process.hdf5` | `(336, 209, 30)` | 2482.6 |
| `radGA/workingfile1.hdf5` | `(336, 209, 41)` | 2482.6 |

Low-energy labels (seed A, 2473.5 eV) are `I0 I1 S.Ka Na.Ka Mg.Ka Al.Ka Si.Ka P.Ka ICR OCR TIME I0STRM I1STRM LASER`. Process files add planes such as `GREY`, `pid`, and `*.Ka-ex`. `img_out` files are RGB/grey images (`energy = 1`, labels `BLUE GREEN RED GREY`) on a finer grid. `img_raw` files are `uint8` image stacks, for example seed B `(20, 1536, 2048, 3)`, with `origin`, `xc`, `yc`, `xfov`, `yfov`, `zoom`, and `rf`. Those are not MCA cubes.

## 3. The MCA cube

| | |
| --- | --- |
| Where | `entry/instrument/detector/data` in each row file |
| Shape per row | `(239, 1, 2048)` = (frame, spectrum axis, channel) |
| Stacked shape | `(302, 239, 2048)` = `(y, x, channel)` |
| Dtype | `float64`, as stored. Not replaced by the int64 stack |
| Channels | 2048 |
| Detector elements in the cube | 1 (the middle axis). Four Xspress3 channels exist only as `CHAN1`–`CHAN4` SCA and ROI attributes |
| Missing or padded pixels | none observed: 302 rows, each of length 239, matching the stack |
| In memory | 302 × 239 × 2048 × 8 = 1,182,564,352 bytes |

Rows are stacked in file order, frame 0 at column 0. This is not unflipped. Each row file restarts `ImageCounter` at 1, and rows 1–3 all have their bright pixel at frame 0 (about 1.8e6 total counts versus about 2e4 for the next frames). There is no motor readout to show a snake. `isVert = 0` on the sibling SMAK map agrees with leaving the row order alone.

The reader does not sum detector elements. It cannot: the spectra were already stored as one array.

## 4. Scalers

Per frame, length 239, so they match the map width. Stacked they are `(302, 239)`.

| Name in the file | Shape per row | Dtype | Kept as a scaler |
| --- | --- | --- | --- |
| `CHAN{1..4}SCA{0..7}` | `(239,)` | float64 | yes, under that name |
| `RingCurrent` | `(239,)` | int8 | no: int8 cannot hold an SSRL ring current (~500 mA); the value is unusable |
| `CHAN{1..4}ROI{1..16}` | `(239,)` | float64 | no: window integrals, not a raw counter |
| `CHAN*ROI*HLM` / `LLM` | `(239,)` | int32 | no: constant edges, one value per row file |
| `ImageCounter` | `(239,)` | int32 | no: 1..239 in every row |
| `TIMESTAMP` | `(239,)` | float64 | no: used only for the scan date |
| `performance/timestamp` | `(239, 5)` | float64 | no: five undocumented columns |

There is no dataset named I0, I1, ICR, OCR, live time, or real time in the row files. On row 1, `CHAN1SCA0` correlates with the spectrum sum (0.9999) but is ~500× larger (mean 4.55e6 versus a spectrum sum whose ratio to the summed SCA0 is about 0.00183). The SCA names are left as written. ROI edges on channel 1, constant across the row, are channels 162–186, 186–216, 273–303, 304–338, 375–409, 454–488, 493–533, 537–577, 583–623, 631–671, 680–720, 731–771, 897–937, 1015–1059, 1210–1254, and 1075–1119. Channel 2's edges differ. These are channel windows, not an eV offset and gain.

I0, I1, I2, ICR, OCR, and TIME do exist as planes of the SMAK map. They are not copied into the raw cube.

## 5. Metadata

| ScanMeta field | In the row files |
| --- | --- |
| energy | not inside the row files. The directory name carries it in eV: `RB_10500_MCA` is 10.5 keV. SMAK `main` `@energy` is the same 10500.0 eV. A directory name without `_<eV>_MCA` leaves energy empty |
| dwell time | not present. Frame spacing is about 50.05 ms and is not stored as a dwell |
| step size (y, x, µm) | not present. SMAK `xdata` / `ydata` step 0.01 with no unit |
| beam size (y, x, µm) | not present |
| detector model | `Quantum Detectors` + `Xspress3` on `detector/NDAttributes` |
| MCA offset and gain (eV/channel) | not stored in the row files. The reader applies the Xspress3 calibration from SMAK `seed_config.cfg`: offset −138.453 eV, gain 11.837075 eV/channel. Channel `n` is `offset + n * gain`, written as `energy_ev` |
| date | `TIMESTAMP` as an EPICS-epoch host time. Row 1 frame 0 is 2023-08-21 |
| operator | not present |
| beamline | not present. `RingCurrent` source `SR-DI-DCCT-01:SIGNAL` names an SSRL PV, not a beamline id |
| scan name | file stem `Radish_seedB_001` |
| sample code | the same stem. It is the file name, not an internal attribute |
| reader | `ssrl` |
| raw files | the 302 row files plus `Radish_seedB_001_MCA.hdf5` |
| study | not in the files. The watcher sets it from the first folder under the raw root (`radAB`) |

Also in the files, with no ScanMeta field: hostname, ImageCounter, the 16 ROI windows and their integrals, the eight SCA counters per Xspress3 channel, ring current, the five-column performance timestamp, SMAK `origin`, `isVert`, `comments`, `labels`, stage coordinates, ion chambers, and the image-header fields `xc`, `yc`, `xfov`, `yfov`, `zoom`, `rf`.

## 6. Decisions

These were open in the files alone. The reader uses the following, because the crate contract is an acquired MCA cube and the rest of this work had to land on one choice:

- The scan is the NeXus row set plus its `_MCA.hdf5` stack. SMAK maps, images, JPEG, and zip do not match `patterns` (`*_MCA/*.hdf5`).
- The cube is the float64 `data` array, axis order `(y, x, channel)`, middle axis dropped because its length is 1. The int64 stack is a witness: each row must equal `trunc(spectra)`. It is not the stored cube.
- Detector elements are not summed. Four channels remain as `CHANnSCAm` scalers.
- `RingCurrent` is not a scaler. It is stored as int8, which cannot represent ~500 mA, so it cannot be used for normalisation.
- Rows are not reversed.
- A missing row, a missing stack, or a non-contiguous index withholds the group. A truncated or inconsistent file raises `ValueError` naming that file.
- Incident energy is the eV number in the `*_MCA` directory name, stored as keV. Emission energy of channel `n` is `-138.453 + 11.837075 * n` eV. Dwell, step, beam size, operator, and beamline stay empty. The SMAK sibling is not read.
- Fe Kα (6404 eV) falls at channel 553. A total-counts image is still the sum over channels.

`radGA` does not convert. Its spectra are not in this tree.

The test fixture under `etl/tests/fixtures/ssrl/SYN_10500_MCA/` is synthetic: `make_fixture.py` writes 2 rows of 4 frames with 2048 channels in the tree, dtypes and attributes above, and a stack built with the same truncation. It holds no measured data.

## 7. What the crate does not capture

- SMAK element planes, I0/I1/I2, ICR, OCR, TIME, and stage axes.
- ROI integrals and ROI channel windows.
- Per-pixel TIMESTAMP and the performance timestamp block.
- Optical images and JPEG previews.
- An Fe-channel image. The emission axis is stored; the element plane is not generated.
- Any scan in `radGA`.

Candidate aims-leaf slots the beamline records and `schemas/xfm/raw.yaml` does not have: ring-current PV name, per-channel SCA meanings, ROI window edges, EPICS timestamp array, areaDetector hostname, and the SMAK stage coordinates and ion-chamber names.

## 8. Run on the real tree

The pre-ingest writer stores the cube as OME-Zarr `(c, y, x)` in `scan.ome.zarr`, with scalers beside it. The numbers below are from a conversion of this scan: the cube is `(302, 239, 2048)` float64.

```bash
OUT=~/Projects/TMP_DATA_CACHE_XFM
RAW=~/Projects/XRF/Seeds
uv run xfm-etl convert --reader ssrl $RAW/radAB/RB_10500_MCA/*.hdf5 --out $OUT --study test
uv run xfm-etl watch $RAW --reader ssrl --out $OUT --once --stable 0
```

`mca` pixel `[0, 10, :8]` matches row 1 of `Radish_seedB_001_1.hdf5`. The record has detector model `Quantum Detectors Xspress3`, date `2023-08-21`, scan name and sample code `Radish_seedB_001`, incident energy 10.5 keV from the directory name, and `energy_ev` from offset −138.453 eV and gain 11.837075 eV/channel. Dwell stays empty. There are 303 raw files. `scratch/seedB_total_counts.png` is the sum over channels. The map shows the seed.

`watch` finds one complete scan. `radGA` has nothing that matches. A zstd crate of this scan was about 112 MB, against 1,377,345,970 bytes of raw HDF5 for the rows and the stack.

