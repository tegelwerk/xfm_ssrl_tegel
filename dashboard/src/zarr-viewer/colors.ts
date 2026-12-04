import type { ColormapName } from "./viewerStore";

type Stop = [number, number, number, number];

const VIRIDIS: Stop[] = [
  [0, 68, 1, 84],
  [0.25, 59, 82, 139],
  [0.5, 33, 145, 140],
  [0.75, 94, 201, 98],
  [1, 253, 231, 37],
];

const MAGMA: Stop[] = [
  [0, 0, 0, 4],
  [0.25, 81, 18, 124],
  [0.5, 183, 55, 121],
  [0.75, 252, 137, 97],
  [1, 252, 253, 191],
];

const GRAY: Stop[] = [
  [0, 16, 16, 16],
  [1, 245, 245, 245],
];

export function lutBytes(name: ColormapName): Uint8Array {
  const stops = name === "magma" ? MAGMA : name === "gray" ? GRAY : VIRIDIS;
  const count = 256;
  const bytes = new Uint8Array(count * 4);
  for (let i = 0; i < count; i += 1) {
    const t = i / (count - 1);
    let left = stops[0];
    let right = stops[stops.length - 1];
    for (let s = 0; s < stops.length - 1; s += 1) {
      if (t >= stops[s][0] && t <= stops[s + 1][0]) {
        left = stops[s];
        right = stops[s + 1];
        break;
      }
    }
    const span = right[0] - left[0] || 1;
    const mix = (t - left[0]) / span;
    bytes[i * 4] = Math.round(left[1] + (right[1] - left[1]) * mix);
    bytes[i * 4 + 1] = Math.round(left[2] + (right[2] - left[2]) * mix);
    bytes[i * 4 + 2] = Math.round(left[3] + (right[3] - left[3]) * mix);
    bytes[i * 4 + 3] = 255;
  }
  return bytes;
}

export function cssGradient(name: ColormapName): string {
  const bytes = lutBytes(name);
  const steps = [0, 64, 128, 192, 255].map((index) => {
    const red = bytes[index * 4];
    const green = bytes[index * 4 + 1];
    const blue = bytes[index * 4 + 2];
    return `rgb(${red}, ${green}, ${blue}) ${Math.round((index / 255) * 100)}%`;
  });
  return `linear-gradient(to top, ${steps.join(", ")})`;
}
