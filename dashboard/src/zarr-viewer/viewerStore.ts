export type Scale = "linear" | "log";
export type ColormapName = "viridis" | "magma" | "gray";

export type Line = {
  label: string;
  energyKeV: number;
  edgeKeV: number | null;
  edgeLabel: string;
  channel: number;
};

export type ViewerState = {
  channels: number;
  height: number;
  width: number;
  row: number;
  col: number;
  energyIndex: number;
  energiesKeV: Float64Array | null;
  colorMin: number;
  colorMax: number;
  autoRange: boolean;
  scale: Scale;
  gamma: number;
  colormap: ColormapName;
  elements: Line[];
  activeElement: string | null;
};

const empty: ViewerState = {
  channels: 0,
  height: 0,
  width: 0,
  row: 0,
  col: 0,
  energyIndex: 0,
  energiesKeV: null,
  colorMin: 0,
  colorMax: 1,
  autoRange: true,
  scale: "log",
  gamma: 1,
  colormap: "viridis",
  elements: [],
  activeElement: null,
};

let state: ViewerState = { ...empty };
const listeners = new Set<() => void>();

export function getState(): ViewerState {
  return state;
}

export function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function commit(partial: Partial<ViewerState>): void {
  state = { ...state, ...partial };
  for (const listener of listeners) listener();
}

export function resetViewer(): void {
  state = { ...empty, elements: [] };
  for (const listener of listeners) listener();
}

export function moveEnergy(index: number): void {
  const next = clamp(index, 0, Math.max(0, state.channels - 1));
  const line = state.elements.find((item) => item.label === state.activeElement);
  const active = line && line.channel === next ? line.label : null;
  commit({ energyIndex: next, activeElement: active });
}

export function selectPixel(row: number, col: number): void {
  commit({
    row: clamp(row, 0, Math.max(0, state.height - 1)),
    col: clamp(col, 0, Math.max(0, state.width - 1)),
  });
}

export function selectElement(label: string): void {
  const line = state.elements.find((item) => item.label === label);
  if (!line || line.channel < 0) return;
  commit({ activeElement: line.label, energyIndex: line.channel, autoRange: true });
}

function clamp(value: number, low: number, high: number): number {
  return Math.min(high, Math.max(low, Math.floor(value)));
}
