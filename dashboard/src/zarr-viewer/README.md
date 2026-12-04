# Zarr linked viewer

The Inspect **Zarr** tab draws one energy slice of `mca-0` (axes `c, y, x`) and the spectrum at the selected pixel. Array bytes come from the library at `/api/local/array/{id}/{part}?slice=`, which proxies the local Tiled server. `energy_ev` is emission energy in eV, one value per channel. Element lines and edges are `schemas/xfm/elementsenergies.yaml`. `schemas/xfm/inspect.yaml` names that file, lists tags that can be attached to a scan, and sets `precrop`, the pixels left out of every drawn map. Column 0 is omitted because it holds a per-row sum. The stored arrays are not rewritten. Both files are served by `GET /api/inspect`.

## Real scan

1. Start the library (`tegel-xfm-library`) and the dashboard (`npm run dev` in `dashboard/`).
2. Open Organize and assign a scan to an active project, or use one that is already assigned.
3. Open Inspect, pick that project and subproject, and click the card.
4. The heatmap fills in bands at the middle channel. Click a pixel for its spectrum. Drag the spectrum cursor, or pick an element, to re-slice the map.

## Synthetic cube

Open the Zarr tab with `?demo=1` (for example `http://127.0.0.1:5176/inspect/zarr?demo=1` after choosing a card). The card still selects the tab, and the viewer uses an in-memory `(64, 24, 24)` cube with a peak at Fe Kα instead of Tiled.

The same `CubeSource` methods (`info`, `planeBand`, `spectrum`) are what a local Tiled cube must satisfy: part `mca-0` shaped `(c, y, x)`, optional part `energy_ev` of length `c`, and NumPy slices `index,y0:y1,:` and `:,row,col`.
