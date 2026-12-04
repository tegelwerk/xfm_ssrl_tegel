export function blurScore(
  score: Float32Array,
  height: number,
  width: number,
  sigma: number,
): Float32Array {
  if (sigma <= 0) return score.slice();
  const radius = Math.min(32, Math.max(1, Math.ceil(sigma * 3)));
  const kernel = new Float32Array(radius * 2 + 1);
  let weight = 0;
  for (let offset = -radius; offset <= radius; offset += 1) {
    const value = Math.exp(-(offset * offset) / (2 * sigma * sigma));
    kernel[offset + radius] = value;
    weight += value;
  }
  for (let index = 0; index < kernel.length; index += 1) kernel[index] /= weight;
  const horizontal = new Float32Array(score.length);
  const out = new Float32Array(score.length);
  for (let row = 0; row < height; row += 1) {
    for (let col = 0; col < width; col += 1) {
      let sum = 0;
      for (let offset = -radius; offset <= radius; offset += 1) {
        const x = Math.min(width - 1, Math.max(0, col + offset));
        sum += score[row * width + x] * kernel[offset + radius];
      }
      horizontal[row * width + col] = sum;
    }
  }
  for (let row = 0; row < height; row += 1) {
    for (let col = 0; col < width; col += 1) {
      let sum = 0;
      for (let offset = -radius; offset <= radius; offset += 1) {
        const y = Math.min(height - 1, Math.max(0, row + offset));
        sum += horizontal[y * width + col] * kernel[offset + radius];
      }
      out[row * width + col] = sum;
    }
  }
  return out;
}

export function labelsFromScore(score: Float32Array, threshold: number): Uint8Array {
  const labels = new Uint8Array(score.length);
  for (let index = 0; index < score.length; index += 1) {
    labels[index] = score[index] >= threshold ? 1 : 0;
  }
  return labels;
}

export function dilateForeground(
  labels: Uint8Array,
  height: number,
  width: number,
  times: number,
): Uint8Array {
  const steps = Math.max(0, Math.floor(times));
  let current = labels;
  for (let step = 0; step < steps; step += 1) {
    const next = current.slice();
    for (let row = 0; row < height; row += 1) {
      for (let col = 0; col < width; col += 1) {
        const index = row * width + col;
        if (current[index] === 1) continue;
        let hit = false;
        for (let dy = -1; dy <= 1 && !hit; dy += 1) {
          for (let dx = -1; dx <= 1; dx += 1) {
            const y = row + dy;
            const x = col + dx;
            if (y < 0 || x < 0 || y >= height || x >= width) continue;
            if (current[y * width + x] === 1) {
              hit = true;
              break;
            }
          }
        }
        if (hit) next[index] = 1;
      }
    }
    current = next;
  }
  return current;
}

export function maskFromScore(
  score: Float32Array,
  height: number,
  width: number,
  sigma: number,
  threshold: number,
  dilate: number,
): Uint8Array {
  return dilateForeground(
    labelsFromScore(blurScore(score, height, width, sigma), threshold),
    height,
    width,
    dilate,
  );
}
