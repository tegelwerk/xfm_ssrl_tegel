import { ReactNode, createContext, useContext, useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import {
  assignments,
  card,
  catalog,
  projects,
  type CardForm,
  type Hit,
  type Placement,
  type ProjectRecord,
  type Subproject,
} from "./api";
import { MapThumb } from "./InspectionPage";
import { ZarrLinkedViewer } from "./zarr-viewer/ZarrLinkedViewer";

type Choice = { key: string; path: string[]; label: string };

type InspectState = {
  form: CardForm | null;
  active: ProjectRecord[];
  projectId: string;
  setProjectId: (id: string) => void;
  choices: Choice[];
  pathKey: string;
  setPathKey: (key: string) => void;
  shown: Hit[];
  openId: string;
  open: Hit | null;
  openScan: (id: string) => void;
  message: string;
};

const InspectContext = createContext<InspectState | null>(null);

function useInspect(): InspectState {
  const state = useContext(InspectContext);
  if (!state) throw new Error("Inspect tabs need InspectProvider");
  return state;
}

export function InspectProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [hits, setHits] = useState<Hit[]>([]);
  const [form, setForm] = useState<CardForm | null>(null);
  const [active, setActive] = useState<ProjectRecord[]>([]);
  const [places, setPlaces] = useState<Record<string, Placement[]>>({});
  const [projectId, setProjectId] = useState("");
  const [pathKey, setPathKey] = useState("");
  const [openId, setOpenId] = useState("");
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
  }, []);

  useEffect(() => {
    if (!location.pathname.startsWith("/inspect")) return;
    let cancel = false;
    assignments()
      .then((found) => {
        if (!cancel) setPlaces(found);
      })
      .catch((error: Error) => {
        if (!cancel) setMessage(error.message);
      });
    return () => {
      cancel = true;
    };
  }, [location.pathname]);

  const project = active.find((item) => item.id === projectId);
  const choices = flatten(project?.subprojects || []);

  useEffect(() => {
    const next = flatten(active.find((item) => item.id === projectId)?.subprojects || []);
    if (!next.some((item) => item.key === pathKey)) setPathKey(next[0]?.key || "");
  }, [active, projectId, pathKey]);

  const shown = hits.filter((hit) =>
    (places[hit.id] || []).some(
      (place) => place.project_id === projectId && place.path.join("\u0000") === pathKey,
    ),
  );
  const open = hits.find((hit) => hit.id === openId) || null;

  function openScan(id: string) {
    setOpenId(id);
    navigate("/inspect/zarr");
  }

  return (
    <InspectContext.Provider
      value={{
        form,
        active,
        projectId,
        setProjectId,
        choices,
        pathKey,
        setPathKey,
        shown,
        openId,
        open,
        openScan,
        message,
      }}
    >
      {children}
    </InspectContext.Provider>
  );
}

export function InspectCards() {
  const { form, active, projectId, setProjectId, choices, pathKey, setPathKey, shown, openScan, message } =
    useInspect();

  return (
    <div>
      {message && <p>{message}</p>}
      <div className="xfm-assign">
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
            value={pathKey}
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
      </div>
      {form && shown.length === 0 && <p className="xfm-section-note">No scans in this subproject.</p>}
      <div className="xfm-cards">
        {form &&
          shown.map((hit) => (
            <button key={hit.id} type="button" className="xfm-card" onClick={() => openScan(hit.id)}>
              <h3>{hit.properties[form.title] || hit.name}</h3>
              {form.visual && (
                <MapThumb
                  id={hit.id}
                  part={form.visual.part}
                  crop={form.visual.crop || { height: 100, width: 100 }}
                />
              )}
              <dl>
                {form.fields.map((field) => (
                  <div key={field.name}>
                    <dt>{field.label}</dt>
                    <dd>{hit.properties[field.name]}</dd>
                  </div>
                ))}
              </dl>
            </button>
          ))}
      </div>
    </div>
  );
}

export function InspectZarr() {
  const { form, open } = useInspect();
  const demo = new URLSearchParams(window.location.search).has("demo");
  if (demo) return <ZarrLinkedViewer id="demo" title="Synthetic cube" demo />;
  if (!open || !form) {
    return <p className="xfm-section-note">Choose a card to open its Zarr.</p>;
  }
  const title = String(open.properties[form.title] || open.name || open.id);
  return <ZarrLinkedViewer id={open.id} title={title} />;
}

function flatten(nodes: Subproject[], prefix: string[] = []): Choice[] {
  const rows: Choice[] = [];
  for (const node of nodes) {
    const path = [...prefix, node.name];
    rows.push({ key: path.join("\u0000"), path, label: path.join(" / ") });
    rows.push(...flatten(node.subprojects || [], path));
  }
  return rows;
}
