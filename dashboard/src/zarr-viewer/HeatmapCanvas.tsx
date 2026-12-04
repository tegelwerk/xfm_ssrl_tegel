import { useEffect, useRef } from "react";
import {
  DataTexture,
  FloatType,
  GLSL3,
  Mesh,
  NearestFilter,
  OrthographicCamera,
  PlaneGeometry,
  RGBAFormat,
  RedFormat,
  Scene,
  ShaderMaterial,
  UnsignedByteType,
  Vector3,
  WebGLRenderer,
} from "three";
import { cssGradient, lutBytes } from "./colors";
import { BAND, type CubeSource } from "./tiled";
import { commit, getState, selectPixel, subscribe, type ViewerState } from "./viewerStore";

type Overlay = {
  readout: HTMLDivElement;
  cross: HTMLDivElement;
  bar: HTMLDivElement;
  min: HTMLSpanElement;
  max: HTMLSpanElement;
  label: HTMLDivElement;
  x0: HTMLSpanElement;
  x1: HTMLSpanElement;
  y0: HTMLSpanElement;
  y1: HTMLSpanElement;
};

export type Pixel = { row: number; col: number };
export type LassoPolygon = { className: string; points: Pixel[] };

type MaskHooks = {
  lasso: boolean;
  polygons: LassoPolygon[];
  labels: Uint8Array | null;
  showMask: boolean;
  onLasso?: (points: Pixel[]) => void;
};

export function HeatmapCanvas({
  source,
  lasso = false,
  polygons = [],
  labels = null,
  showMask = true,
  onLasso,
}: {
  source: CubeSource;
  lasso?: boolean;
  polygons?: LassoPolygon[];
  labels?: Uint8Array | null;
  showMask?: boolean;
  onLasso?: (points: Pixel[]) => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const readoutRef = useRef<HTMLDivElement>(null);
  const crossRef = useRef<HTMLDivElement>(null);
  const barRef = useRef<HTMLDivElement>(null);
  const minRef = useRef<HTMLSpanElement>(null);
  const maxRef = useRef<HTMLSpanElement>(null);
  const labelRef = useRef<HTMLDivElement>(null);
  const x0Ref = useRef<HTMLSpanElement>(null);
  const x1Ref = useRef<HTMLSpanElement>(null);
  const y0Ref = useRef<HTMLSpanElement>(null);
  const y1Ref = useRef<HTMLSpanElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const hooks = useRef<MaskHooks>({ lasso, polygons, labels, showMask, onLasso });
  const viewRef = useRef<{ sync: () => void; paintOverlay: () => void; dispose: () => void } | null>(null);
  hooks.current = { lasso, polygons, labels, showMask, onLasso };

  useEffect(() => {
    const canvas = canvasRef.current;
    const readout = readoutRef.current;
    const cross = crossRef.current;
    const bar = barRef.current;
    const min = minRef.current;
    const max = maxRef.current;
    const label = labelRef.current;
    const x0 = x0Ref.current;
    const x1 = x1Ref.current;
    const y0 = y0Ref.current;
    const y1 = y1Ref.current;
    if (!canvas || !readout || !cross || !bar || !min || !max || !label || !x0 || !x1 || !y0 || !y1) {
      return;
    }
    const view = attach(
      canvas, source, { readout, cross, bar, min, max, label, x0, x1, y0, y1 }, svgRef.current, hooks,
    );
    viewRef.current = view;
    const stop = subscribe(() => view.sync());
    view.sync();
    return () => {
      viewRef.current = null;
      stop();
      view.dispose();
    };
  }, [source]);

  useEffect(() => {
    viewRef.current?.paintOverlay();
  }, [lasso, polygons, labels, showMask]);

  return (
    <div className="xfm-heatmap">
      <canvas ref={canvasRef} />
      <svg ref={svgRef} className="xfm-lasso" />
      <div ref={crossRef} className="xfm-cross" />
      <div ref={readoutRef} className="xfm-readout" />
      <div ref={labelRef} className="xfm-heat-label" />
      <div className="xfm-colorbar">
        <div ref={barRef} />
        <span ref={maxRef} />
        <span ref={minRef} />
      </div>
      <span ref={x0Ref} className="xfm-axis xfm-axis-x0" />
      <span ref={x1Ref} className="xfm-axis xfm-axis-x1" />
      <span ref={y0Ref} className="xfm-axis xfm-axis-y0" />
      <span ref={y1Ref} className="xfm-axis xfm-axis-y1" />
    </div>
  );
}

function attach(
  canvas: HTMLCanvasElement,
  source: CubeSource,
  overlay: Overlay,
  svg: SVGSVGElement | null,
  hooks: { current: MaskHooks },
) {
  const renderer = new WebGLRenderer({ canvas, antialias: false, alpha: false });
  renderer.setClearColor(0xe0f2fe);
  const scene = new Scene();
  const camera = new OrthographicCamera(-1, 1, 1, -1, -10, 10);
  camera.position.set(0, 0, 1);
  const material = new ShaderMaterial({
    glslVersion: GLSL3,
    uniforms: {
      uData: { value: null },
      uLut: { value: lutTexture("viridis") },
      uMin: { value: 0 },
      uMax: { value: 1 },
      uLog: { value: 1 },
      uGamma: { value: 1 },
      uMask: { value: blankMask() },
      uShowMask: { value: 0 },
    },
    vertexShader: `
      out vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      precision highp float;
      in vec2 vUv;
      out vec4 fragColor;
      uniform sampler2D uData;
      uniform sampler2D uLut;
      uniform float uMin;
      uniform float uMax;
      uniform float uLog;
      uniform float uGamma;
      uniform sampler2D uMask;
      uniform float uShowMask;
      void main() {
        float v = texture(uData, vUv).r;
        if (v != v) {
          fragColor = vec4(0.75, 0.75, 0.75, 1.0);
          return;
        }
        float x = v;
        float lo = uMin;
        float hi = uMax;
        if (uLog > 0.5) {
          x = log(1.0 + max(x, 0.0));
          lo = log(1.0 + max(uMin, 0.0));
          hi = log(1.0 + max(uMax, 0.0));
        }
        float span = hi - lo;
        float t = span == 0.0 ? 0.0 : clamp((x - lo) / span, 0.0, 1.0);
        t = pow(t, max(uGamma, 0.05));
        fragColor = texture(uLut, vec2(t, 0.5));
        if (uShowMask > 0.5 && texture(uMask, vUv).r > 0.5) {
          fragColor = mix(fragColor, vec4(0.75, 0.11, 0.23, 1.0), 0.45);
        }
      }
    `,
  });
  const root = new Mesh(new PlaneGeometry(1, 1), material);
  scene.add(root);

  let pixels = new Float32Array();
  let texture: DataTexture | null = null;
  let width = 0;
  let height = 0;
  let view = { cx: 0, cy: 0, halfH: 1 };
  let loading = -1;
  let sliceReady = false;
  let controller: AbortController | null = null;
  let frame = 0;
  let dragging = false;
  let moved = false;
  let lastX = 0;
  let lastY = 0;
  const pointer = new Vector3();

  function maxTexture(): number {
    const gl = renderer.getContext();
    return gl.getParameter(gl.MAX_TEXTURE_SIZE) as number;
  }

  function build(nextWidth: number, nextHeight: number) {
    width = nextWidth;
    height = nextHeight;
    pixels = new Float32Array(width * height);
    pixels.fill(Number.NaN);
    texture?.dispose();
    const limit = maxTexture();
    if (width <= limit && height <= limit) {
      texture = new DataTexture(pixels, width, height, RedFormat, FloatType);
      texture.flipY = true;
      texture.magFilter = NearestFilter;
      texture.minFilter = NearestFilter;
      texture.generateMipmaps = false;
      texture.needsUpdate = true;
      material.uniforms.uData.value = texture;
      root.scale.set(width, height, 1);
      root.position.set(0, 0, 0);
      root.visible = true;
    }
    view = { cx: 0, cy: 0, halfH: height / 2 };
    loading = -1;
    fit();
  }

  function tileIfNeeded(nextWidth: number, nextHeight: number) {
    const limit = maxTexture();
    if (nextWidth <= limit && nextHeight <= limit) {
      build(nextWidth, nextHeight);
      return;
    }
    width = nextWidth;
    height = nextHeight;
    pixels = new Float32Array(width * height);
    pixels.fill(Number.NaN);
    root.visible = false;
    const tiles: Mesh[] = [];
    for (let y = 0; y < height; y += limit) {
      for (let x = 0; x < width; x += limit) {
        const tw = Math.min(limit, width - x);
        const th = Math.min(limit, height - y);
        const tilePixels = new Float32Array(tw * th);
        tilePixels.fill(Number.NaN);
        const tileTexture = new DataTexture(tilePixels, tw, th, RedFormat, FloatType);
        tileTexture.flipY = true;
        tileTexture.magFilter = NearestFilter;
        tileTexture.minFilter = NearestFilter;
        tileTexture.generateMipmaps = false;
        tileTexture.needsUpdate = true;
        const tileMaterial = material.clone();
        tileMaterial.uniforms = {
          ...material.uniforms,
          uData: { value: tileTexture },
          uMask: { value: blankMask() },
          uShowMask: { value: 0 },
        };
        const tile = new Mesh(new PlaneGeometry(1, 1), tileMaterial);
        tile.scale.set(tw, th, 1);
        tile.position.set(x + tw / 2 - width / 2, height / 2 - (y + th / 2), 0);
        tile.userData = { x, y, tw, th, pixels: tilePixels, texture: tileTexture };
        scene.add(tile);
        tiles.push(tile);
      }
    }
    root.userData.tiles = tiles;
    view = { cx: 0, cy: 0, halfH: height / 2 };
    loading = -1;
    fit();
  }

  function fit() {
    const aspect = canvas.clientWidth / Math.max(1, canvas.clientHeight);
    camera.left = view.cx - view.halfH * aspect;
    camera.right = view.cx + view.halfH * aspect;
    camera.top = view.cy + view.halfH;
    camera.bottom = view.cy - view.halfH;
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
  }

  function render() {
    const box = canvas.getBoundingClientRect();
    renderer.setPixelRatio(window.devicePixelRatio || 1);
    renderer.setSize(Math.max(1, box.width), Math.max(1, box.height), false);
    fit();
    renderer.render(scene, camera);
    paintOverlay();
  }

  function upload() {
    const tiles = root.userData.tiles as Mesh[] | undefined;
    if (!tiles) {
      if (texture) texture.needsUpdate = true;
      return;
    }
    for (const tile of tiles) {
      const meta = tile.userData as { x: number; y: number; tw: number; th: number; pixels: Float32Array; texture: DataTexture };
      for (let row = 0; row < meta.th; row += 1) {
        meta.pixels.set(pixels.subarray((meta.y + row) * width + meta.x, (meta.y + row) * width + meta.x + meta.tw), row * meta.tw);
      }
      meta.texture.needsUpdate = true;
    }
  }

  async function load(index: number) {
    controller?.abort();
    const local = new AbortController();
    controller = local;
    loading = index;
    sliceReady = false;
    pixels.fill(Number.NaN);
    upload();
    render();
    try {
      for (let y = 0; y < height; y += BAND) {
        if (local.signal.aborted || getState().energyIndex !== index) return;
        const y1 = Math.min(height, y + BAND);
        const band = await source.planeBand(index, y, y1, local.signal);
        if (local.signal.aborted || getState().energyIndex !== index) return;
        pixels.set(band.subarray(0, (y1 - y) * width), y * width);
        upload();
        render();
        paintReadout(getState());
      }
    } catch (error) {
      if ((error as Error).name === "AbortError") return;
      return;
    }
    if (getState().energyIndex !== index) return;
    sliceReady = true;
    if (getState().autoRange) applyAutoRange();
  }

  function applyAutoRange() {
    const low = percentile(pixels, 0.01);
    const high = percentile(pixels, 0.99);
    const colorMin = low >= 0 ? 0 : tenth(low);
    let colorMax = tenth(high);
    if (colorMax <= colorMin) colorMax = colorMin + 0.1;
    if (getState().colorMin === colorMin && getState().colorMax === colorMax) return;
    commit({ colorMin, colorMax });
  }

  function schedule() {
    if (frame) cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => {
      frame = 0;
      const latest = getState().energyIndex;
      if (latest === loading && controller && !controller.signal.aborted) return;
      void load(latest);
    });
  }

  function worldAt(event: { clientX: number; clientY: number }): { x: number; y: number } {
    const box = canvas.getBoundingClientRect();
    const ndcX = ((event.clientX - box.left) / box.width) * 2 - 1;
    const ndcY = -((event.clientY - box.top) / box.height) * 2 + 1;
    pointer.set(ndcX, ndcY, 0).unproject(camera);
    return { x: pointer.x, y: pointer.y };
  }

  function paintReadout(current: ViewerState, event?: PointerEvent) {
    let row = current.row;
    let col = current.col;
    if (event) {
      const world = worldAt(event);
      col = Math.floor(world.x + width / 2);
      row = Math.floor(height / 2 - world.y);
    }
    if (row < 0 || col < 0 || row >= height || col >= width) {
      overlay.readout.hidden = true;
      return;
    }
    const value = pixels[row * width + col];
    overlay.readout.hidden = false;
    overlay.readout.textContent = Number.isFinite(value)
      ? `${row}, ${col} · ${value.toFixed(1)}`
      : `${row}, ${col} · …`;
    if (event) {
      const box = canvas.getBoundingClientRect();
      overlay.readout.style.left = `${event.clientX - box.left + 12}px`;
      overlay.readout.style.top = `${event.clientY - box.top + 12}px`;
    }
  }

  function paintCross(current: ViewerState) {
    const x = current.col + 0.5 - width / 2;
    const y = height / 2 - (current.row + 0.5);
    pointer.set(x, y, 0).project(camera);
    const box = canvas.getBoundingClientRect();
    overlay.cross.style.left = `${(pointer.x * 0.5 + 0.5) * box.width}px`;
    overlay.cross.style.top = `${(-pointer.y * 0.5 + 0.5) * box.height}px`;
    const line = current.elements.find((item) => item.label === current.activeElement);
    overlay.label.textContent = line
      ? `${line.label} · ${line.energyKeV.toFixed(3)} keV`
      : "";
  }

  function applyStyle(current: ViewerState) {
    material.uniforms.uMin.value = current.colorMin;
    material.uniforms.uMax.value = current.colorMax;
    material.uniforms.uLog.value = current.scale === "log" ? 1 : 0;
    material.uniforms.uGamma.value = current.gamma;
    const previous = material.uniforms.uLut.value as DataTexture;
    if (previous.userData.name !== current.colormap) {
      const next = lutTexture(current.colormap);
      next.userData.name = current.colormap;
      previous.dispose();
      material.uniforms.uLut.value = next;
    }
    overlay.bar.style.background = cssGradient(current.colormap);
    overlay.min.textContent = current.colorMin.toFixed(1);
    overlay.max.textContent = current.colorMax.toFixed(1);
    const tiles = root.userData.tiles as Mesh[] | undefined;
    if (tiles) {
      for (const tile of tiles) {
        const tileMaterial = tile.material as ShaderMaterial;
        tileMaterial.uniforms.uMin.value = current.colorMin;
        tileMaterial.uniforms.uMax.value = current.colorMax;
        tileMaterial.uniforms.uLog.value = current.scale === "log" ? 1 : 0;
        tileMaterial.uniforms.uGamma.value = current.gamma;
        tileMaterial.uniforms.uLut.value = material.uniforms.uLut.value;
      }
    }
  }

  function sync() {
    const current = getState();
    if (current.width < 1 || current.height < 1) return;
    if (current.width !== width || current.height !== height) {
      const tiles = root.userData.tiles as Mesh[] | undefined;
      tiles?.forEach((tile) => {
        tile.geometry.dispose();
        (tile.material as ShaderMaterial).dispose();
        scene.remove(tile);
      });
      root.userData.tiles = undefined;
      const limit = maxTexture();
      if (current.width > limit || current.height > limit) tileIfNeeded(current.width, current.height);
      else build(current.width, current.height);
      overlay.x0.textContent = "0";
      overlay.x1.textContent = String(current.width - 1);
      overlay.y0.textContent = "0";
      overlay.y1.textContent = String(current.height - 1);
    }
    applyStyle(current);
    if (current.energyIndex !== loading) schedule();
    else if (current.autoRange && sliceReady) applyAutoRange();
    paintCross(current);
    render();
  }

  let drafting = false;
  let draft: Pixel[] = [];
  let shown: Uint8Array | null = null;
  let maskOn = false;

  function pixelAt(event: { clientX: number; clientY: number }): Pixel | null {
    const world = worldAt(event);
    const col = Math.floor(world.x + width / 2);
    const row = Math.floor(height / 2 - world.y);
    if (row < 0 || col < 0 || row >= height || col >= width) return null;
    return { row, col };
  }

  function screenAt(row: number, col: number): { x: number; y: number } {
    pointer.set(col + 0.5 - width / 2, height / 2 - (row + 0.5), 0).project(camera);
    const box = canvas.getBoundingClientRect();
    return {
      x: (pointer.x * 0.5 + 0.5) * box.width,
      y: (-pointer.y * 0.5 + 0.5) * box.height,
    };
  }

  function paintOverlay() {
    const labels = hooks.current.labels;
    const visible = hooks.current.showMask;
    const changed = labels !== shown || visible !== maskOn;
    if (changed) {
      shown = labels;
      maskOn = visible;
      uploadMask(labels);
      renderer.render(scene, camera);
    }
    paintVectors();
  }

  function uploadMask(labels: Uint8Array | null) {
    const show = hooks.current.showMask && !!labels && labels.length === width * height;
    const tiles = root.userData.tiles as Mesh[] | undefined;
    if (!tiles) {
      material.uniforms.uShowMask.value = show ? 1 : 0;
      if (show && labels) replaceMask(material, marked(labels), width, height);
      return;
    }
    for (const tile of tiles) {
      const tileMaterial = tile.material as ShaderMaterial;
      const meta = tile.userData as { x: number; y: number; tw: number; th: number };
      tileMaterial.uniforms.uShowMask.value = show ? 1 : 0;
      if (!show || !labels) continue;
      const crop = new Uint8Array(meta.tw * meta.th);
      for (let row = 0; row < meta.th; row += 1) {
        const start = (meta.y + row) * width + meta.x;
        crop.set(marked(labels.subarray(start, start + meta.tw)), row * meta.tw);
      }
      replaceMask(tileMaterial, crop, meta.tw, meta.th);
    }
  }

  function paintVectors() {
    if (!svg) return;
    const box = canvas.getBoundingClientRect();
    svg.setAttribute("viewBox", `0 0 ${box.width} ${box.height}`);
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    for (const polygon of hooks.current.polygons) drawShape("polygon", polygon.points, polygon.className);
    if (draft.length > 1) drawShape("polyline", draft, "");
  }

  function drawShape(kind: "polygon" | "polyline", points: Pixel[], className: string) {
    if (!svg) return;
    const node = document.createElementNS("http://www.w3.org/2000/svg", kind);
    node.setAttribute("points", points.map((point) => {
      const spot = screenAt(point.row, point.col);
      return `${spot.x},${spot.y}`;
    }).join(" "));
    const foreground = className === "foreground";
    node.setAttribute("fill", kind === "polyline" ? "none" : foreground ? "rgba(190,18,60,0.28)" : "rgba(3,105,161,0.28)");
    node.setAttribute("stroke", foreground ? "#be123c" : "#0369a1");
    node.setAttribute("stroke-width", "1.5");
    svg.append(node);
  }

  function onPointerDown(event: PointerEvent) {
    if (hooks.current.lasso && !event.shiftKey) {
      drafting = true;
      const point = pixelAt(event);
      draft = point ? [point] : [];
      paintVectors();
      return;
    }
    dragging = true;
    moved = false;
    lastX = event.clientX;
    lastY = event.clientY;
    canvas.setPointerCapture(event.pointerId);
  }

  function onPointerMove(event: PointerEvent) {
    paintReadout(getState(), event);
    if (drafting) {
      const point = pixelAt(event);
      const last = draft[draft.length - 1];
      if (point && (!last || last.row !== point.row || last.col !== point.col)) draft.push(point);
      paintVectors();
      return;
    }
    if (!dragging) return;
    const dx = event.clientX - lastX;
    const dy = event.clientY - lastY;
    if (Math.abs(dx) + Math.abs(dy) > 3) moved = true;
    lastX = event.clientX;
    lastY = event.clientY;
    const box = canvas.getBoundingClientRect();
    const worldPerPixel = (camera.top - camera.bottom) / box.height;
    view.cx -= dx * worldPerPixel;
    view.cy += dy * worldPerPixel;
    render();
    paintCross(getState());
  }

  function onPointerUp(event: PointerEvent) {
    if (drafting) {
      drafting = false;
      if (draft.length >= 3) hooks.current.onLasso?.(draft.slice());
      draft = [];
      paintVectors();
      return;
    }
    dragging = false;
    if (moved) return;
    const world = worldAt(event);
    const col = Math.floor(world.x + width / 2);
    const row = Math.floor(height / 2 - world.y);
    if (row >= 0 && col >= 0 && row < height && col < width) selectPixel(row, col);
  }

  function onWheel(event: WheelEvent) {
    event.preventDefault();
    const before = worldAt(event);
    view.halfH = Math.min(height * 4, Math.max(4, view.halfH * (event.deltaY > 0 ? 1.12 : 0.88)));
    fit();
    const after = worldAt(event);
    view.cx += before.x - after.x;
    view.cy += before.y - after.y;
    render();
    paintCross(getState());
  }

  function onDoubleClick() {
    if (hooks.current.lasso) return;
    view = { cx: 0, cy: 0, halfH: height / 2 };
    render();
    paintCross(getState());
  }

  canvas.addEventListener("pointerdown", onPointerDown);
  canvas.addEventListener("pointermove", onPointerMove);
  canvas.addEventListener("pointerup", onPointerUp);
  canvas.addEventListener("wheel", onWheel, { passive: false });
  canvas.addEventListener("dblclick", onDoubleClick);
  const lost = (event: Event) => event.preventDefault();
  const restored = () => {
    width = 0;
    height = 0;
    loading = -1;
    sync();
  };
  canvas.addEventListener("webglcontextlost", lost);
  canvas.addEventListener("webglcontextrestored", restored);
  const observer = new ResizeObserver(() => render());
  observer.observe(canvas.parentElement || canvas);

  return {
    sync,
    paintOverlay,
    dispose() {
      controller?.abort();
      if (frame) cancelAnimationFrame(frame);
      observer.disconnect();
      canvas.removeEventListener("pointerdown", onPointerDown);
      canvas.removeEventListener("pointermove", onPointerMove);
      canvas.removeEventListener("pointerup", onPointerUp);
      canvas.removeEventListener("wheel", onWheel);
      canvas.removeEventListener("dblclick", onDoubleClick);
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.removeEventListener("webglcontextrestored", restored);
      texture?.dispose();
      const tiles = root.userData.tiles as Mesh[] | undefined;
      tiles?.forEach((tile) => {
        tile.geometry.dispose();
        const tileMaterial = tile.material as ShaderMaterial;
        (tileMaterial.uniforms.uData.value as DataTexture).dispose();
        tileMaterial.dispose();
      });
      root.geometry.dispose();
      material.dispose();
      (material.uniforms.uLut.value as DataTexture).dispose();
      renderer.dispose();
    },
  };
}

function blankMask(): DataTexture {
  const texture = new DataTexture(new Uint8Array([0]), 1, 1, RedFormat, UnsignedByteType);
  texture.flipY = true;
  texture.magFilter = NearestFilter;
  texture.minFilter = NearestFilter;
  texture.generateMipmaps = false;
  texture.needsUpdate = true;
  return texture;
}

function marked(labels: Uint8Array): Uint8Array {
  const out = new Uint8Array(labels.length);
  for (let i = 0; i < labels.length; i += 1) out[i] = labels[i] ? 255 : 0;
  return out;
}

function replaceMask(target: ShaderMaterial, bytes: Uint8Array, maskWidth: number, maskHeight: number) {
  const previous = target.uniforms.uMask.value as DataTexture;
  const texture = new DataTexture(bytes, maskWidth, maskHeight, RedFormat, UnsignedByteType);
  texture.flipY = true;
  texture.magFilter = NearestFilter;
  texture.minFilter = NearestFilter;
  texture.generateMipmaps = false;
  texture.needsUpdate = true;
  target.uniforms.uMask.value = texture;
  previous.dispose();
}

function lutTexture(name: ViewerState["colormap"]): DataTexture {
  const texture = new DataTexture(lutBytes(name), 256, 1, RGBAFormat, UnsignedByteType);
  texture.userData.name = name;
  texture.magFilter = NearestFilter;
  texture.minFilter = NearestFilter;
  texture.generateMipmaps = false;
  texture.needsUpdate = true;
  return texture;
}

function tenth(value: number): number {
  return Math.round(value * 10) / 10;
}

function percentile(values: Float32Array, fraction: number): number {
  const finite: number[] = [];
  for (const value of values) if (Number.isFinite(value)) finite.push(value);
  if (finite.length === 0) return fraction < 0.5 ? 0 : 1;
  finite.sort((left, right) => left - right);
  const index = Math.min(finite.length - 1, Math.round((finite.length - 1) * fraction));
  return finite[index];
}
