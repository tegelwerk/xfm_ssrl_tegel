import { useEffect, useMemo, useRef, useState } from "react";
import { HeatmapCanvas, type LassoPolygon } from "./HeatmapCanvas";
import { MaskPanel } from "./MaskPanel";
import { ReviewBar } from "./ReviewBar";
import { SpectrumPlot } from "./SpectrumPlot";
import { syntheticSource, tiledSource } from "./tiled";
import {
  commit,
  getState,
  resetViewer,
  selectElement,
  selectPixel,
  subscribe,
  type ColormapName,
  type Scale,
} from "./viewerStore";

export function ZarrLinkedViewer({
  id,
  title,
  demo = false,
}: {
  id: string;
  title: string;
  demo?: boolean;
}) {
  const source = useMemo(() => (demo ? syntheticSource() : tiledSource(id)), [id, demo]);
  const note = useRef<HTMLParagraphElement>(null);
  const [lasso, setLasso] = useState(false);
  const [polygons, setPolygons] = useState<LassoPolygon[]>([]);
  const [labels, setLabels] = useState<Uint8Array | null>(null);
  const [showMask, setShowMask] = useState(true);
  const [activeClass, setActiveClass] = useState("background");

  useEffect(() => {
    let cancel = false;
    source
      .info()
      .then(async (info) => {
        if (cancel) return;
        commit({
          channels: info.channels,
          height: info.height,
          width: info.width,
          energyIndex: openingChannel(info.channels, info.elements),
          energiesKeV: info.energiesKeV,
          elements: info.elements,
          activeElement: info.elements.find((line) => line.label === "Fe Kα" && line.channel >= 0)?.label ?? null,
          autoRange: true,
          colorMin: 0,
          colorMax: 1,
          scale: "log",
          gamma: 1,
          colormap: "viridis",
        });
        selectPixel(Math.floor(info.height / 2), Math.floor(info.width / 2));
        if (note.current) note.current.textContent = info.notes.join(" ");
        const mask = await source.mask();
        if (cancel || !mask) return;
        setLabels(mask);
        setShowMask(true);
      })
      .catch((error: Error) => {
        if (note.current) note.current.textContent = error.message;
      });
    return () => {
      cancel = true;
      resetViewer();
    };
  }, [source]);

  return (
    <section className="xfm-zarr">
      <h2>{title}</h2>
      <ReviewBar id={id} demo={demo} />
      <div className="xfm-viewer">
        <div className="xfm-viewer-tools">
          <ViewerControls />
          <label className="xfm-tick xfm-mask-toggle">
            <input
              type="checkbox"
              checked={showMask}
              disabled={labels === null}
              onChange={() => setShowMask(!showMask)}
            />
            Show mask
          </label>
        </div>
        <p ref={note} className="xfm-section-note" />
        <div className="xfm-viewer-stage">
          <HeatmapCanvas
            source={source}
            lasso={lasso}
            polygons={polygons}
            labels={labels}
            showMask={showMask}
            onLasso={(points) => setPolygons((current) => [...current, { className: activeClass, points }])}
          />
          <div className="xfm-spectrum-wrap">
            <SpectrumPlot source={source} />
            <ElementSelect />
          </div>
        </div>
      </div>
      <MaskPanel
        id={id}
        demo={demo}
        lasso={lasso}
        setLasso={setLasso}
        polygons={polygons}
        setPolygons={setPolygons}
        activeClass={activeClass}
        setActiveClass={setActiveClass}
        onLabels={setLabels}
      />
    </section>
  );
}

function openingChannel(channels: number, elements: { label: string; channel: number }[]): number {
  const iron = elements.find((line) => line.label === "Fe Kα" && line.channel >= 0);
  if (iron) return iron.channel;
  const middle = Math.floor(Math.max(0, channels - 1) / 2);
  return middle;
}

function ViewerControls() {
  const colormap = useRef<HTMLSelectElement>(null);
  const scale = useRef<HTMLSelectElement>(null);
  const low = useRef<HTMLInputElement>(null);
  const high = useRef<HTMLInputElement>(null);
  const gamma = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const pull = () => {
      const current = getState();
      if (colormap.current) colormap.current.value = current.colormap;
      if (scale.current) scale.current.value = current.scale;
      if (low.current && document.activeElement !== low.current) low.current.value = current.colorMin.toFixed(1);
      if (high.current && document.activeElement !== high.current) high.current.value = current.colorMax.toFixed(1);
      if (gamma.current) gamma.current.value = String(current.gamma);
    };
    pull();
    return subscribe(pull);
  }, []);

  return (
    <div className="xfm-assign">
      <label>
        Colormap
        <select
          ref={colormap}
          defaultValue="viridis"
          onChange={(event) => commit({ colormap: event.target.value as ColormapName })}
        >
          <option value="viridis">viridis</option>
          <option value="magma">magma</option>
          <option value="gray">gray</option>
        </select>
      </label>
      <label>
        Scale
        <select
          ref={scale}
          defaultValue="log"
          onChange={(event) => commit({ scale: event.target.value as Scale })}
        >
          <option value="linear">linear</option>
          <option value="log">log</option>
        </select>
      </label>
      <label>
        Min
        <input
          ref={low}
          type="number"
          step={0.1}
          onChange={(event) => commit({ autoRange: false, colorMin: Number(event.target.value) })}
        />
      </label>
      <label>
        Max
        <input
          ref={high}
          type="number"
          step={0.1}
          onChange={(event) => commit({ autoRange: false, colorMax: Number(event.target.value) })}
        />
      </label>
      <label>
        Gamma
        <input
          ref={gamma}
          type="number"
          min={0.2}
          step={0.1}
          defaultValue={1}
          onChange={(event) => commit({ gamma: Number(event.target.value) || 1 })}
        />
      </label>
    </div>
  );
}

function ElementSelect() {
  const ref = useRef<HTMLSelectElement>(null);

  useEffect(() => {
    const pull = () => {
      const select = ref.current;
      if (!select) return;
      const usable = getState().elements.filter((item) => item.channel >= 0);
      if (select.options.length !== usable.length + 1) {
        select.replaceChildren();
        const blank = document.createElement("option");
        blank.value = "";
        blank.textContent = usable.length === 0 ? "No energy axis" : "Element";
        select.append(blank);
        for (const line of usable) {
          const option = document.createElement("option");
          option.value = line.label;
          option.textContent = line.label;
          select.append(option);
        }
      }
      select.disabled = usable.length === 0;
      select.title = usable.length === 0 ? "This cube has no energy axis." : "";
      select.value = getState().activeElement ?? "";
    };
    pull();
    return subscribe(pull);
  }, []);

  return (
    <label className="xfm-element">
      Element
      <select
        ref={ref}
        defaultValue=""
        onChange={(event) => {
          if (event.target.value) selectElement(event.target.value);
        }}
      />
    </label>
  );
}
