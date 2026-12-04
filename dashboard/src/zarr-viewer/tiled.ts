import { array, inspectForm, NO_PRECROP, resource, type InspectElement, type InspectPrecrop } from "../api";
import type { Line } from "./viewerStore";

const MCA = "mca-0";
const ENERGY = "energy_ev";
export const BAND = 32;

export type CubeInfo = {
  channels: number;
  height: number;
  width: number;
  dtype: string;
  energiesKeV: Float64Array | null;
  elements: Line[];
  notes: string[];
};

export interface CubeSource {
  info(): Promise<CubeInfo>;
  planeBand(index: number, y0: number, y1: number, signal: AbortSignal): Promise<Float32Array>;
  spectrum(row: number, col: number, signal: AbortSignal): Promise<Float32Array>;
  mask(): Promise<Uint8Array | null>;
}

export function tiledSource(id: string): CubeSource {
  let dtype = "<f8";
  let width = 0;
  let height = 0;
  let channels = 0;
  let originY = 0;
  let originX = 0;
  return {
    async info() {
      const found = await resource(id);
      const cube = found.parts.find((part) => part.name === MCA);
      const shape = cube?.shape || [];
      if (!cube || shape.length !== 3) {
        throw new Error("this scan has no mca-0 cube");
      }
      dtype = cube.data_type || "<f8";
      channels = shape[0];
      const form = await inspectForm().catch(() => null);
      const window = form?.precrop || NO_PRECROP;
      const framed = frame(shape[1], shape[2], window);
      originY = framed.y0;
      originX = framed.x0;
      height = framed.y1 - framed.y0;
      width = framed.x1 - framed.x0;
      if (height < 1 || width < 1) {
        throw new Error("the display crop removes the whole map");
      }
      const energyPart = found.parts.find((part) => part.name === ENERGY);
      let energiesKeV: Float64Array | null = null;
      const notes: string[] = [];
      if (energyPart?.shape?.[0] === channels) {
        const buffer = await array(id, ENERGY);
        const values = decode(buffer, energyPart.data_type || "<f8", channels);
        energiesKeV = new Float64Array(channels);
        for (let i = 0; i < channels; i += 1) energiesKeV[i] = values[i] / 1000;
      }
      const elements = form ? placeElements(form.energy_units, form.elements, energiesKeV, notes) : [];
      if (form) {
        for (const item of form.rejected) notes.push(`${item.label}: ${item.reason}`);
      }
      if (!energiesKeV) notes.push("This cube has no energy axis, so element lines stay off.");
      if (originX || originY || framed.y1 !== shape[1] || framed.x1 !== shape[2]) {
        notes.push(
          `Showing rows ${originY}–${framed.y1 - 1}, columns ${originX}–${framed.x1 - 1}. The stored array is unchanged.`,
        );
      }
      return { channels, height, width, dtype, energiesKeV, elements, notes };
    },
    planeBand(index, y0, y1, signal) {
      const rows = y1 - y0;
      const slice = `${index},${y0 + originY}:${y1 + originY},${originX}:${originX + width}`;
      return array(id, MCA, slice, signal).then((buffer) => decode(buffer, dtype, rows * width));
    },
    spectrum(row, col, signal) {
      return array(id, MCA, `:,${row + originY},${col + originX}`, signal).then((buffer) =>
        decode(buffer, dtype, channels),
      );
    },
    async mask() {
      if (height < 1 || width < 1) return null;
      try {
        const buffer = await array(id, "mask", `${originY}:${originY + height},${originX}:${originX + width}`);
        const labels = new Uint8Array(buffer);
        return labels.length === height * width ? labels : null;
      } catch {
        return null;
      }
    },
  };
}

export function syntheticSource(): CubeSource {
  const channels = 64;
  const height = 24;
  const width = 24;
  const energiesKeV = new Float64Array(channels);
  for (let i = 0; i < channels; i += 1) energiesKeV[i] = 1 + (i / (channels - 1)) * 11;
  const iron = nearest(energiesKeV, 6.4039);
  const elements: Line[] = [
    { label: "Fe Kα", energyKeV: 6.4039, edgeKeV: 7.112, edgeLabel: "Fe K-edge", channel: iron },
    {
      label: "Zn Kα",
      energyKeV: 8.6389,
      edgeKeV: 9.6586,
      edgeLabel: "Zn K-edge",
      channel: nearest(energiesKeV, 8.6389),
    },
  ];
  const dtype = "<f4";
  return {
    async info() {
      return { channels, height, width, dtype, energiesKeV, elements, notes: ["Synthetic cube."] };
    },
    async planeBand(index, y0, y1) {
      const out = new Float32Array((y1 - y0) * width);
      for (let row = y0; row < y1; row += 1) {
        for (let col = 0; col < width; col += 1) {
          const dy = row - height / 2;
          const dx = col - width / 2;
          const blob = Math.exp(-(dx * dx + dy * dy) / 40);
          const line = Math.exp(-((index - iron) ** 2) / 8);
          out[(row - y0) * width + col] = blob * (20 + 800 * line);
        }
      }
      return out;
    },
    async mask() {
      return null;
    },
    async spectrum(row, col) {
      const out = new Float32Array(channels);
      const dy = row - height / 2;
      const dx = col - width / 2;
      const blob = Math.exp(-(dx * dx + dy * dy) / 40);
      for (let i = 0; i < channels; i += 1) {
        out[i] = blob * (20 + 800 * Math.exp(-((i - iron) ** 2) / 8));
      }
      return out;
    },
  };
}

export function frame(
  height: number,
  width: number,
  crop: InspectPrecrop,
): { y0: number; y1: number; x0: number; x1: number } {
  const y0 = Math.min(height, Math.max(0, crop.top));
  const x0 = Math.min(width, Math.max(0, crop.left));
  const y1 = Math.max(y0, height - Math.max(0, crop.bottom));
  const x1 = Math.max(x0, width - Math.max(0, crop.right));
  return { y0, y1, x0, x1 };
}

function placeElements(
  units: "keV" | "eV",
  raw: InspectElement[],
  energiesKeV: Float64Array | null,
  notes: string[],
): Line[] {
  const scale = units === "eV" ? 1 / 1000 : 1;
  const lines: Line[] = [];
  for (const item of raw) {
    const energyKeV = item.energy * scale;
    const edgeKeV = item.edge == null ? null : item.edge * scale;
    if (!energiesKeV) {
      lines.push({
        label: item.label,
        energyKeV,
        edgeKeV,
        edgeLabel: item.edge_label,
        channel: -1,
      });
      continue;
    }
    const low = energiesKeV[0];
    const high = energiesKeV[energiesKeV.length - 1];
    const span = low <= high ? [low, high] : [high, low];
    if (energyKeV < span[0] || energyKeV > span[1]) {
      notes.push(`${item.label} at ${energyKeV.toFixed(3)} keV is outside the energy axis.`);
      continue;
    }
    lines.push({
      label: item.label,
      energyKeV,
      edgeKeV,
      edgeLabel: item.edge_label,
      channel: nearest(energiesKeV, energyKeV),
    });
  }
  return lines;
}

export function nearest(energies: Float64Array, keV: number): number {
  let best = 0;
  let distance = Infinity;
  for (let i = 0; i < energies.length; i += 1) {
    const gap = Math.abs(energies[i] - keV);
    if (gap < distance) {
      distance = gap;
      best = i;
    }
  }
  return best;
}

export function decode(buffer: ArrayBuffer, dtype: string, count: number): Float32Array {
  const out = new Float32Array(count);
  const big = dtype.startsWith(">");
  const code = dtype.replace(/^[<>|=]/, "");
  const view = new DataView(buffer);
  const width = bytes(code);
  const limit = Math.min(count, width ? Math.floor(buffer.byteLength / width) : 0);
  for (let i = 0; i < limit; i += 1) {
    const offset = i * width;
    out[i] = read(view, code, offset, !big);
  }
  return out;
}

function bytes(code: string): number {
  if (code === "f8" || code === "float64" || code === "i8" || code === "u8" || code === "int64" || code === "uint64") {
    return 8;
  }
  if (code === "f4" || code === "float32" || code === "i4" || code === "u4" || code === "int32" || code === "uint32") {
    return 4;
  }
  if (code === "f2" || code === "i2" || code === "u2" || code === "int16" || code === "uint16") return 2;
  if (code === "i1" || code === "u1" || code === "int8" || code === "uint8") return 1;
  return 8;
}

function read(view: DataView, code: string, offset: number, little: boolean): number {
  if (code === "f4" || code === "float32") return view.getFloat32(offset, little);
  if (code === "u2" || code === "uint16") return view.getUint16(offset, little);
  if (code === "i2" || code === "int16") return view.getInt16(offset, little);
  if (code === "u1" || code === "uint8") return view.getUint8(offset);
  if (code === "i1" || code === "int8") return view.getInt8(offset);
  if (code === "u4" || code === "uint32") return view.getUint32(offset, little);
  if (code === "i4" || code === "int32") return view.getInt32(offset, little);
  return view.getFloat64(offset, little);
}
