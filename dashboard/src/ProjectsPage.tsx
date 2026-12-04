import { FormEvent, ReactNode, createContext, useContext, useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { Paper } from "@blueskyproject/finch";
import { useClassifiers } from "./classifiers";
import {
  activateProject,
  projectForm,
  projects,
  saveProject,
  type ProjectField,
  type ProjectForm,
  type ProjectRecord,
  type Subproject,
} from "./api";

const empty = { id: "", name: "", description: "", active: false };

type ProjectsState = {
  form: ProjectForm | null;
  query: string;
  setQuery: (value: string) => void;
  found: ProjectRecord[];
  draft: ProjectRecord;
  setDraft: (project: ProjectRecord) => void;
  message: string;
  saved: string;
  setSaved: (value: string) => void;
  onSearch: (event: FormEvent) => Promise<void>;
  edit: (project: ProjectRecord) => void;
  blank: () => void;
  onSave: (event: FormEvent) => Promise<void>;
  onActive: (project: ProjectRecord, active: boolean) => Promise<void>;
};

const ProjectsContext = createContext<ProjectsState | null>(null);

function useProjects(): ProjectsState {
  const state = useContext(ProjectsContext);
  if (!state) throw new Error("Projects tabs need ProjectsProvider");
  return state;
}

export function ProjectsProvider({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const [form, setForm] = useState<ProjectForm | null>(null);
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<ProjectRecord[]>([]);
  const [draft, setDraft] = useState<ProjectRecord>({
    ...empty,
    subprojects: [],
    people: [],
  });
  const [message, setMessage] = useState("");
  const [saved, setSaved] = useState("");

  useEffect(() => {
    projectForm()
      .then(async (spec) => {
        setForm(spec);
        setFound(await projects());
      })
      .catch((error: Error) => setMessage(error.message));
  }, []);

  async function onSearch(event: FormEvent) {
    event.preventDefault();
    setMessage("");
    try {
      const list = await projects(query);
      setFound(list);
      const active = list.filter((item) => item.active).length;
      setMessage(list.length + (list.length === 1 ? " project" : " projects") + ", " + active + " active");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Search failed");
    }
  }

  function edit(project: ProjectRecord) {
    setDraft({
      ...project,
      subprojects: copyNodes(project.subprojects),
      people: project.people.map((item) => ({ ...item })),
    });
    setSaved("");
    navigate("/projects/construct");
  }

  function blank() {
    const people = form?.hierarchy.project.contains.find((slot) => !slot.nested);
    setDraft({
      ...empty,
      description: "",
      subprojects: [],
      people: people ? [row(people.fields)] : [],
    });
    setSaved("");
  }

  async function onSave(event: FormEvent) {
    event.preventDefault();
    setSaved("");
    try {
      const project = await saveProject(draft);
      setDraft(project);
      setFound(await projects(query));
      setSaved("Saved");
    } catch (error) {
      setSaved(error instanceof Error ? error.message : "Save failed");
    }
  }

  async function onActive(project: ProjectRecord, active: boolean) {
    const updated = await activateProject(project.id, active);
    setFound(found.map((item) => (item.id === updated.id ? updated : item)));
    if (draft.id === updated.id) setDraft(updated);
  }

  return (
    <ProjectsContext.Provider
      value={{
        form,
        query,
        setQuery,
        found,
        draft,
        setDraft,
        message,
        saved,
        setSaved,
        onSearch,
        edit,
        blank,
        onSave,
        onActive,
      }}
    >
      {children}
    </ProjectsContext.Provider>
  );
}

export function ProjectSearch() {
  const { form, query, setQuery, found, message, onSearch, edit, onActive } = useProjects();
  if (!form) {
    return <Paper size="full">{message && <p className="xfm-status">{message}</p>}</Paper>;
  }
  return (
    <Paper size="full">
      <form onSubmit={onSearch}>
        <div className="xfm-fields">
          <label className="xfm-field xfm-field-wide">
            Search
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="name, description, person, or classifier"
            />
          </label>
        </div>
        <div className="xfm-action-row">
          <button className="xfm-action" type="submit">
            Search
          </button>
          {message && <p className="xfm-status">{message}</p>}
        </div>
      </form>
      <div className="xfm-project-list">
        {found.map((project) => (
          <div key={project.id} className="xfm-project">
            <label className="xfm-check">
              <input
                type="checkbox"
                checked={project.active}
                onChange={(event) => onActive(project, event.target.checked)}
              />
              Active
            </label>
            <button className="xfm-project-open" type="button" onClick={() => edit(project)}>
              <strong>{project.name}</strong>
              <span>{project.description}</span>
              <SubprojectNames nodes={project.subprojects} />
            </button>
          </div>
        ))}
      </div>
      <Classifiers query={query} />
    </Paper>
  );
}

export function ProjectConstruct() {
  const { form, draft, setDraft, saved, blank, onSave, message } = useProjects();
  if (!form) {
    return <Paper size="full">{message && <p className="xfm-status">{message}</p>}</Paper>;
  }
  return (
    <Paper size="full">
      <form className="xfm-setup-section" onSubmit={onSave}>
        <div className="xfm-action-row">
          <button className="xfm-action" type="button" onClick={blank}>
            New
          </button>
        </div>
        <h3 className="xfm-section-title">{form.hierarchy.project.label}</h3>
        <div className="xfm-fields">
          {form.hierarchy.project.fields.map((field) => (
            <label key={field.name} className="xfm-field xfm-field-wide">
              {field.label}
              <input
                value={text(draft, field.name)}
                onChange={(event) => setDraft({ ...draft, [field.name]: event.target.value })}
              />
            </label>
          ))}
        </div>
        {form.hierarchy.project.contains.map((slot) =>
          slot.nested ? (
            <SubprojectNodes
              key={slot.name}
              label={slot.label}
              fields={slot.fields}
              nodes={draft.subprojects}
              onChange={(subprojects) => setDraft({ ...draft, subprojects })}
            />
          ) : (
            <Group
              key={slot.name}
              label={slot.label}
              fields={slot.fields}
              rows={draft.people}
              onChange={(people) => setDraft({ ...draft, people })}
            />
          ),
        )}
        <div className="xfm-action-row">
          <button className="xfm-action" type="submit">
            Save
          </button>
          {saved && <p className="xfm-status">{saved}</p>}
        </div>
      </form>
      <Classifiers />
    </Paper>
  );
}

function Classifiers({ query = "" }: { query?: string }) {
  const { items, active, retrieve, refresh } = useClassifiers();
  useEffect(() => {
    refresh().catch(() => undefined);
  }, [refresh]);
  const shown = items.filter((item) => matchesClassifier(item, query));
  return (
    <section className="xfm-setup-section">
      <div className="xfm-action-row">
        <h3 className="xfm-section-title">Classifiers</h3>
        <button className="xfm-action" type="button" onClick={() => refresh().catch(() => undefined)}>
          Refresh
        </button>
      </div>
      <p className="xfm-section-note">
        LDA foreground/background classifiers saved from a lasso. Retrieve one, then apply it on the Zarr tab.
      </p>
      <ul className="xfm-lasso-list">
        {shown.map((item) => (
          <li key={`${item.scan_id}:${item.slug}`}>
            <strong>{item.name}</strong>
            <span>{classifierKind(item.classes)} · {item.channels} channels</span>
            <button
              type="button"
              className={active?.slug === item.slug && active.scan_id === item.scan_id ? "xfm-action is-on" : "xfm-action"}
              onClick={() => retrieve(item)}
            >
              Retrieve
            </button>
          </li>
        ))}
        {shown.length === 0 && (
          <li>{items.length === 0 ? "No classifiers saved yet." : "No classifiers match."}</li>
        )}
      </ul>
    </section>
  );
}

function classifierKind(classes: string[]): string {
  const names = new Set(classes.map((name) => name.toLowerCase()));
  if (names.has("foreground") && names.has("background")) return "LDA foreground/background";
  if (classes.length === 0) return "LDA";
  return `LDA ${classes.join(" / ")}`;
}

function matchesClassifier(
  item: { name: string; slug: string; scan_id: string; classes: string[] },
  query: string,
): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  return [item.name, item.slug, item.scan_id, classifierKind(item.classes), ...item.classes]
    .join(" ")
    .toLowerCase()
    .includes(needle);
}

function SubprojectNodes({
  label,
  fields,
  nodes,
  onChange,
}: {
  label: string;
  fields: ProjectField[];
  nodes: Subproject[];
  onChange: (nodes: Subproject[]) => void;
}) {
  function setNode(index: number, patch: Partial<Subproject>) {
    onChange(nodes.map((node, itemIndex) => (itemIndex === index ? { ...node, ...patch } : node)));
  }

  return (
    <div className="xfm-nested">
      {nodes.map((node, index) => (
        <div key={index} className="xfm-nested-item">
          <div className="xfm-fields">
            {fields.map((field) => (
              <label key={field.name} className="xfm-field">
                {field.label}
                <input
                  value={node[field.name as "name" | "description"] || ""}
                  onChange={(event) => setNode(index, { [field.name]: event.target.value })}
                />
              </label>
            ))}
            <button
              className="xfm-action"
              type="button"
              onClick={() => onChange(nodes.filter((_, itemIndex) => itemIndex !== index))}
            >
              Remove
            </button>
          </div>
          <SubprojectNodes
            label={label}
            fields={fields}
            nodes={node.subprojects}
            onChange={(subprojects) => setNode(index, { subprojects })}
          />
        </div>
      ))}
      <div className="xfm-action-row">
        <button className="xfm-action" type="button" onClick={() => onChange([...nodes, emptyNode()])}>
          Add {label}
        </button>
      </div>
    </div>
  );
}

function SubprojectNames({ nodes }: { nodes: Subproject[] }) {
  if (nodes.length === 0) return null;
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

function emptyNode(): Subproject {
  return { name: "", description: "", subprojects: [] };
}

function copyNodes(nodes: Subproject[]): Subproject[] {
  return (nodes || []).map((node) => ({
    name: node.name || "",
    description: node.description || "",
    subprojects: copyNodes(node.subprojects || []),
  }));
}

function Group({
  label,
  fields,
  rows,
  onChange,
}: {
  label: string;
  fields: ProjectField[];
  rows: Record<string, string>[];
  onChange: (rows: Record<string, string>[]) => void;
}) {
  function setCell(index: number, name: string, value: string) {
    onChange(rows.map((item, itemIndex) => (itemIndex === index ? { ...item, [name]: value } : item)));
  }

  return (
    <div className="xfm-repeater">
      <h3 className="xfm-section-title">{label}</h3>
      {rows.map((item, index) => (
        <div key={index} className="xfm-fields">
          {fields.map((field) => (
            <label key={field.name} className="xfm-field">
              {field.label}
              <input
                value={item[field.name] || ""}
                onChange={(event) => setCell(index, field.name, event.target.value)}
              />
            </label>
          ))}
          <button
            className="xfm-action"
            type="button"
            onClick={() => onChange(rows.filter((_, itemIndex) => itemIndex !== index))}
          >
            Remove
          </button>
        </div>
      ))}
      <div className="xfm-action-row">
        <button className="xfm-action" type="button" onClick={() => onChange([...rows, row(fields)])}>
          Add {label}
        </button>
      </div>
    </div>
  );
}

function row(fields: ProjectField[]): Record<string, string> {
  return Object.fromEntries(fields.map((field) => [field.name, ""]));
}

function text(project: ProjectRecord, name: string): string {
  const value = (project as unknown as Record<string, string>)[name];
  return value || "";
}
