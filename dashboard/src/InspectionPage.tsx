import { useEffect, useRef, useState } from "react";
import {
  array,
  assignScans,
  assignments,
  removeScans,
  card,
  catalog,
  inspectForm,
  NO_PRECROP,
  projects,
  resource,
  type CardForm,
  type Hit,
  type Part,
  type Placement,
  type ProjectRecord,
  type Subproject,
} from "./api";
import { frame } from "./zarr-viewer/tiled";

export default function InspectionPage() {
  const [hits, setHits] = useState<Hit[]>([]);
  const [form, setForm] = useState<CardForm | null>(null);
  const [active, setActive] = useState<ProjectRecord[]>([]);
  const [places, setPlaces] = useState<Record<string, Placement[]>>({});
  const [selected, setSelected] = useState<string[]>([]);
  const [unassignedOnly, setUnassignedOnly] = useState(false);
  const [projectId, setProjectId] = useState("");
  const [pathKey, setPathKey] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    catalog()
      .then(setHits)
      .catch((error: Error) => setMessage(error.message));
    card()
      .then(setForm)
      .catch((error: Error) => setMessage(error.message));
    projects("", true)
      .then((found) => {
        setActive(found);
        setProjectId((current) => current || found[0]?.id || "");
      })
      .catch((error: Error) => setMessage(error.message));
    assignments()
      .then(setPlaces)
      .catch((error: Error) => setMessage(error.message));
  }, []);

  const project = active.find((item) => item.id === projectId);
  const choices = flatten(project?.subprojects || []);
  const chosen = choices.find((item) => item.key === pathKey) || choices[0];

  useEffect(() => {
    const next = flatten(active.find((item) => item.id === projectId)?.subprojects || []);
    if (!next.some((item) => item.key === pathKey)) setPathKey(next[0]?.key || "");
  }, [active, projectId, pathKey]);

  const shown = hits.filter((hit) => !unassignedOnly || !(places[hit.id] || []).length);

  function toggle(id: string) {
    setSelected((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    );
  }

  async function onAssign() {
    if (!selected.length || !project || !chosen) return;
    setMessage("");
    try {
      setPlaces(await assignScans(selected, project.id, chosen.path));
      setSelected([]);
    } catch (error) {
      setMessage((error as Error).message);
    }
  }

  async function onRemove() {
    if (!selected.length || !project) return;
    setMessage("");
    try {
      setPlaces(await removeScans(selected, project.id));
      setSelected([]);
    } catch (error) {
      setMessage((error as Error).message);
    }
  }

  return (
    <div>
      {message && <p>{message}</p>}
      <section className="xfm-shortlist">
        <h3 className="xfm-section-title">Active projects</h3>
        {active.length === 0 && (
          <p className="xfm-section-note">Activate projects on the Projects tab.</p>
        )}
        {active.map((item) => (
          <div key={item.id} className="xfm-project">
            <div>
              <strong>{item.name}</strong>
              <div>{item.description}</div>
              <SubprojectNames nodes={item.subprojects} />
            </div>
          </div>
        ))}
      </section>
      <div className="xfm-assign">
        <label className="xfm-check">
          <input
            type="checkbox"
            checked={unassignedOnly}
            onChange={(event) => setUnassignedOnly(event.target.checked)}
          />
          Show unassigned data only
        </label>
        <label>
          Project
          <select
            value={projectId}
            onChange={(event) => setProjectId(event.target.value)}
            disabled={active.length === 0}
          >
            {active.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Subproject
          <select
            value={chosen?.key || ""}
            onChange={(event) => setPathKey(event.target.value)}
            disabled={choices.length === 0}
          >
            {choices.map((item) => (
              <option key={item.key} value={item.key}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <button
          className="xfm-action"
          type="button"
          disabled={selected.length === 0 || !chosen}
          onClick={onAssign}
        >
          Assign
        </button>
        <button
          className="xfm-action xfm-remove"
          type="button"
          disabled={selected.length === 0 || !project}
          onClick={onRemove}
        >
          Remove
        </button>
        <span className="xfm-status">
          {selected.length === 0 ? "Select cards" : `${selected.length} selected`}
        </span>
      </div>
      <div className="xfm-cards">
        {form &&
          shown.map((hit) => {
            const membership = places[hit.id] || [];
            return (
              <button
                key={hit.id}
                type="button"
                aria-pressed={selected.includes(hit.id)}
                className={selected.includes(hit.id) ? "xfm-card is-selected" : "xfm-card"}
                onClick={() => toggle(hit.id)}
              >
                <h3>{hit.properties[form.title] || hit.name}</h3>
                {form.visual && (
                  <MapThumb
                    id={hit.id}
                    part={form.visual.part}
                    crop={form.visual.crop || { height: 100, width: 100 }}
                  />
                )}
                <ul className="xfm-places">
                  {membership.length === 0 && <li>Unassigned</li>}
                  {membership.map((place) => (
                    <li key={place.project_id}>
                      {place.project} / {place.subproject}
                    </li>
                  ))}
                </ul>
                <dl>
                  {form.fields.map((field) => (
                    <div key={field.name}>
                      <dt>{field.label}</dt>
                      <dd>{hit.properties[field.name]}</dd>
                    </div>
                  ))}
                </dl>
              </button>
            );
          })}
      </div>
    </div>
  );
}

function flatten(nodes: Subproject[], prefix: string[] = []): { key: string; path: string[]; label: string }[] {
  const rows: { key: string; path: string[]; label: string }[] = [];
  for (const node of nodes) {
    const path = [...prefix, node.name];
    rows.push({ key: path.join("\u0000"), path, label: path.join(" / ") });
    rows.push(...flatten(node.subprojects || [], path));
  }
  return rows;
}

export function MapThumb({
  id,
  part,
  crop,
}: {
  id: string;
  part: string;
  crop: { height: number; width: number };
}) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    let cancel = false;
    resource(id)
      .then(async (found) => {
        const selected = found.parts.find((item) => item.name === part);
        const shape = selected?.shape || [];
        if (!selected || shape.length < 2) return;
        const height = shape[shape.length - 2];
        const width = shape[shape.length - 1];
        const margins = await inspectForm()
          .then((spec) => spec.precrop)
          .catch(() => NO_PRECROP);
        const box = frame(height, width, margins);
        const [dy0, dy1] = center(box.y1 - box.y0, crop.height);
        const [dx0, dx1] = center(box.x1 - box.x0, crop.width);
        const y0 = box.y0 + dy0;
        const y1 = box.y0 + dy1;
        const x0 = box.x0 + dx0;
        const x1 = box.x0 + dx1;
        if (y1 <= y0 || x1 <= x0) return;
        const window = `${y0}:${y1},${x0}:${x1}`;
        const slice = shape.length > 2 ? `0,${window}` : window;
        const buffer = await array(id, selected.name, slice);
        if (cancel || !canvas.current) return;
        paint(canvas.current, decode(buffer, selected, [y1 - y0, x1 - x0]));
      })
      .catch(() => undefined);
    return () => {
      cancel = true;
    };
  }, [id, part, crop.height, crop.width]);

  return <canvas ref={canvas} width={480} height={280} />;
}

function center(length: number, size: number): [number, number] {
  const axis = Math.max(0, Math.floor(length));
  const wanted = Number.isFinite(size) ? Math.floor(size) : axis;
  const span = Math.min(axis, Math.max(0, wanted));
  const start = Math.min(axis, Math.max(0, Math.floor((axis - span) / 2)));
  const stop = Math.min(axis, start + span);
  return [start, stop];
}

function paint(canvas: HTMLCanvasElement, plane: number[][]) {
  const height = plane.length;
  const width = plane[0]?.length || 0;
  if (!width || !height) return;
  const context = canvas.getContext("2d");
  if (!context) return;
  let low = Infinity;
  let high = -Infinity;
  for (const row of plane) {
    for (const value of row) {
      const scaled = Math.log1p(Math.max(0, value));
      if (scaled < low) low = scaled;
      if (scaled > high) high = scaled;
    }
  }
  const span = high - low || 1;
  const image = context.createImageData(width, height);
  for (let y = 0; y < height; y += 1) {
    for (let x = 0; x < width; x += 1) {
      const scaled = Math.log1p(Math.max(0, plane[y][x]));
      const shade = Math.round((1 - (scaled - low) / span) * 255);
      const offset = (y * width + x) * 4;
      image.data[offset] = shade;
      image.data[offset + 1] = Math.round(shade * 0.55);
      image.data[offset + 2] = 40;
      image.data[offset + 3] = 255;
    }
  }
  context.canvas.width = width;
  context.canvas.height = height;
  context.putImageData(image, 0, 0);
}

function SubprojectNames({ nodes }: { nodes: Subproject[] }) {
  if (!nodes || nodes.length === 0) return null;
  return (
    <ul className="xfm-tree">
      {nodes.map((node, index) => (
        <li key={index}>
          {node.name}
          <SubprojectNames nodes={node.subprojects} />
        </li>
      ))}
    </ul>
  );
}

function decode(buffer: ArrayBuffer, part: Part, shape: number[]): number[][] {
  const dtype = part.data_type || "<f8";
  const values = dtype.startsWith("|i1") || dtype === "int8" || dtype === "bool"
    ? new Int8Array(buffer)
    : new Float64Array(buffer);
  const height = shape[0];
  const width = shape[1];
  const rows: number[][] = [];
  for (let y = 0; y < height; y += 1) {
    const row: number[] = [];
    for (let x = 0; x < width; x += 1) row.push(values[y * width + x]);
    rows.push(row);
  }
  return rows;
}
