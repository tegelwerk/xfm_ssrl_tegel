import { useEffect, useState } from "react";
import { PlotlyHeatmap } from "@blueskyproject/finch";
import {
  array,
  catalog,
  projects,
  resource,
  type Hit,
  type Part,
  type ProjectRecord,
  type Resource,
  type Subproject,
} from "./api";

const HIDDEN = new Set(["mca-1", "mca-2", "energy_ev"]);

export default function InspectionPage() {
  const [hits, setHits] = useState<Hit[]>([]);
  const [active, setActive] = useState<ProjectRecord[]>([]);
  const [open, setOpen] = useState<Resource | null>(null);
  const [part, setPart] = useState("");
  const [channel, setChannel] = useState(0);
  const [energy, setEnergy] = useState<Float64Array | null>(null);
  const [plane, setPlane] = useState<number[][] | null>(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    catalog()
      .then(setHits)
      .catch((error: Error) => setMessage(error.message));
    projects("", true)
      .then(setActive)
      .catch((error: Error) => setMessage(error.message));
  }, []);

  const maps = (open?.parts || []).filter(
    (item) => item.family === "array" && (item.shape || []).length >= 2 && !HIDDEN.has(item.name),
  );

  useEffect(() => {
    if (!open) return;
    const selected = maps.find((item) => item.name === part) || maps[0];
    if (!selected) return;
    let cancel = false;
    const shape = selected.shape || [];
    const index = shape.length > 2 ? Math.min(channel, shape[0] - 1) : 0;
    const slice = shape.length > 2 ? `${index},:,:` : undefined;
    array(open.id, selected.name, slice)
      .then((buffer) => {
        if (!cancel) setPlane(decode(buffer, selected, shape.length > 2 ? [shape[shape.length - 2], shape[shape.length - 1]] : shape));
      })
      .catch((error: Error) => setMessage(error.message));
    return () => {
      cancel = true;
    };
  }, [open, part, channel]);

  async function openHit(hit: Hit) {
    setMessage("");
    setPlane(null);
    setEnergy(null);
    const found = await resource(hit.id);
    setOpen(found);
    const designated = found.parts.find((item) => item.designated);
    setPart(designated?.name || "total_counts");
    setChannel(0);
    if (found.parts.some((item) => item.name === "energy_ev")) {
      const buffer = await array(found.id, "energy_ev");
      setEnergy(new Float64Array(buffer));
    }
  }

  const selected = maps.find((item) => item.name === part);
  const channels = selected && (selected.shape || []).length > 2 ? selected.shape![0] : 0;
  const label = energy && channels ? energy[Math.min(channel, energy.length - 1)].toFixed(1) + " eV" : "";

  return (
    <div>
      <p>{message}</p>
      <section className="xfm-shortlist">
        <h3 className="xfm-section-title">Active projects</h3>
        {active.length === 0 && (
          <p className="xfm-section-note">Activate projects on the Projects tab.</p>
        )}
        {active.map((project) => (
          <div key={project.id} className="xfm-project">
            <div>
              <strong>{project.name}</strong>
              <div>{project.description}</div>
              <SubprojectNames nodes={project.subprojects} />
            </div>
          </div>
        ))}
      </section>
      <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" }}>
        {hits.map((hit) => (
          <button key={hit.id} type="button" onClick={() => openHit(hit)}>
            <strong>{hit.properties.scan_name || hit.name}</strong>
            <div>{hit.properties.study}</div>
            <div>{hit.properties.energy_kev} keV</div>
            <div>{hit.properties.map_shape}</div>
          </button>
        ))}
      </div>
      {open && (
        <section>
          <h2>{open.name || open.id}</h2>
          <pre>{JSON.stringify(open.metadata, null, 2)}</pre>
          <label>
            Map
            <select value={part} onChange={(event) => { setPart(event.target.value); setChannel(0); }}>
              {maps.map((item) => (
                <option key={item.name} value={item.name}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          {channels > 1 && (
            <label>
              Channel {channel} {label}
              <input
                type="range"
                min={0}
                max={channels - 1}
                value={channel}
                onChange={(event) => setChannel(Number(event.target.value))}
              />
            </label>
          )}
          {plane && <PlotlyHeatmap array={plane} title={part} showScale colorScale="Viridis" />}
        </section>
      )}
    </div>
  );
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
