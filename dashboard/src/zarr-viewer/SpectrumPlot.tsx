import { useEffect, useRef } from "react";
import uPlot from "uplot";
import "uplot/dist/uPlot.min.css";
import { nearest, type CubeSource } from "./tiled";
import { getState, moveEnergy, selectElement, subscribe, type ViewerState } from "./viewerStore";

/** Future band-integrated map. Drag-select stays off until that work starts. */
export interface BandSelect {
  startChannel: number;
  endChannel: number;
}

export const bandSelect: { enabled: false; range: BandSelect | null } = {
  enabled: false,
  range: null,
};

export function SpectrumPlot({ source }: { source: CubeSource }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const host = ref.current;
    if (!host) return;
    const element: HTMLDivElement = host;
    let plot: uPlot | null = null;
    let controller: AbortController | null = null;
    let row = -1;
    let col = -1;

    function mount(current: ViewerState) {
      if (plot || current.channels < 1) return;
      plot = new uPlot(options(element, current), blank(current), element);
    }

    async function load(current: ViewerState) {
      controller?.abort();
      const local = new AbortController();
      controller = local;
      const requestRow = current.row;
      const requestCol = current.col;
      try {
        const values = await source.spectrum(requestRow, requestCol, local.signal);
        if (local.signal.aborted) return;
        if (!plot) mount(getState());
        if (!plot) return;
        const latest = getState();
        const xs = latest.energiesKeV
          ? Array.from(latest.energiesKeV)
          : Array.from({ length: values.length }, (_, index) => index);
        plot.setData([xs, Array.from(values)], true);
        row = requestRow;
        col = requestCol;
        plot.redraw();
      } catch (error) {
        if ((error as Error).name === "AbortError") return;
      }
    }

    const stop = subscribe(() => {
      const current = getState();
      if (current.channels < 1) return;
      if (!plot) mount(current);
      if (current.row !== row || current.col !== col) void load(current);
      else plot?.redraw();
    });
    const current = getState();
    mount(current);
    if (current.channels > 0) void load(current);
    const observer = new ResizeObserver(() => {
      if (!plot) return;
      plot.setSize({ width: element.clientWidth, height: Math.max(180, element.clientHeight) });
    });
    observer.observe(element);
    return () => {
      stop();
      controller?.abort();
      observer.disconnect();
      plot?.destroy();
    };
  }, [source]);

  return <div ref={ref} className="xfm-spectrum" />;
}

function blank(current: ViewerState): uPlot.AlignedData {
  const count = Math.max(1, current.channels);
  const xs = current.energiesKeV
    ? Array.from(current.energiesKeV)
    : Array.from({ length: count }, (_, index) => index);
  return [xs, xs.map(() => 0)];
}

function options(host: HTMLDivElement, current: ViewerState): uPlot.Options {
  return {
    width: host.clientWidth || 480,
    height: Math.max(180, host.clientHeight || 280),
    series: [{}, { stroke: "#0284c7", width: 1 }],
    axes: [{ label: current.energiesKeV ? "keV" : "channel" }, { label: "counts" }],
    scales: { x: { time: false } },
    cursor: { show: false },
    legend: { show: false },
    plugins: [cursorPlugin()],
  };
}

function cursorPlugin(): uPlot.Plugin {
  return {
    hooks: {
      draw: [
        (plot) => {
          const current = getState();
          const ctx = plot.ctx;
          ctx.save();
          ctx.font = "12px sans-serif";
          for (const line of current.elements) {
            if (line.channel < 0) continue;
            drawMarker(plot, line.energyKeV, line.label === current.activeElement ? "#9f1239" : "rgba(7,48,75,0.35)", []);
            if (line.edgeKeV != null) drawMarker(plot, line.edgeKeV, "rgba(7,48,75,0.25)", [3, 3]);
          }
          const energies = current.energiesKeV;
          const xValue = energies ? energies[current.energyIndex] : current.energyIndex;
          const left = plot.valToPos(xValue, "x", true);
          ctx.beginPath();
          ctx.moveTo(left, plot.bbox.top);
          ctx.lineTo(left, plot.bbox.top + plot.bbox.height);
          ctx.strokeStyle = "#07304b";
          ctx.lineWidth = 1.5;
          ctx.setLineDash([]);
          ctx.stroke();
          ctx.fillStyle = "#07304b";
          const caption = energies ? `${xValue.toFixed(3)} keV` : `ch ${current.energyIndex}`;
          ctx.fillText(caption, Math.min(left + 4, plot.bbox.left + plot.bbox.width - 64), plot.bbox.top + 14);
          ctx.restore();
        },
      ],
      ready: [
        (plot) => {
          plot.over.tabIndex = 0;
          let drag = false;
          const choose = (event: PointerEvent) => {
            const value = plot.posToVal(event.offsetX, "x");
            const energies = getState().energiesKeV;
            moveEnergy(energies ? nearest(energies, value) : Math.round(value));
          };
          plot.over.addEventListener("pointerdown", (event) => {
            const hit = markerAt(plot, event.offsetX);
            if (hit) {
              selectElement(hit);
              return;
            }
            drag = true;
            plot.over.setPointerCapture(event.pointerId);
            choose(event);
          });
          plot.over.addEventListener("pointermove", (event) => {
            if (drag) choose(event);
          });
          plot.over.addEventListener("pointerup", () => {
            drag = false;
          });
          plot.over.addEventListener("keydown", (event) => {
            if (event.key === "ArrowLeft") moveEnergy(getState().energyIndex - 1);
            if (event.key === "ArrowRight") moveEnergy(getState().energyIndex + 1);
          });
        },
      ],
    },
  };
}

function drawMarker(plot: uPlot, keV: number, color: string, dash: number[]) {
  const left = plot.valToPos(keV, "x", true);
  const ctx = plot.ctx;
  ctx.beginPath();
  ctx.moveTo(left, plot.bbox.top);
  ctx.lineTo(left, plot.bbox.top + plot.bbox.height);
  ctx.strokeStyle = color;
  ctx.lineWidth = 1;
  ctx.setLineDash(dash);
  ctx.stroke();
  ctx.setLineDash([]);
}

function markerAt(plot: uPlot, offsetX: number): string | null {
  const current = getState();
  if (!current.energiesKeV) return null;
  for (const line of current.elements) {
    if (line.channel < 0) continue;
    const left = plot.valToPos(line.energyKeV, "x");
    if (Math.abs(left - offsetX) <= 6) return line.label;
  }
  return null;
}
