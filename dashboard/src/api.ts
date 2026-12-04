export type InstrumentSubclass = {
  name: string;
  facility: string;
  beamline: string[];
};

export type SearchField = {
  name: string;
  label: string;
  type: "text" | "date-range" | "instrument";
  subclasses?: InstrumentSubclass[];
};

export type Hit = {
  id: string;
  name: string | null;
  properties: Record<string, string>;
};

export type Part = {
  name: string;
  shape: number[] | null;
  data_type: string | null;
  designated: boolean;
  family: string;
};

export type Resource = {
  id: string;
  name: string | null;
  metadata: Record<string, string>;
  parts: Part[];
};

async function read(response: Response): Promise<unknown> {
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = (body as { detail?: string }).detail || response.statusText;
    throw new Error(detail);
  }
  return body;
}

export type SetupField = {
  name: string;
  label: string;
  value: string;
  wide: boolean;
};

export type SetupSection = {
  name: string;
  title: string;
  description: string;
  connect: boolean;
  fields: SetupField[];
};

export async function setup(): Promise<SetupSection[]> {
  const body = (await read(await fetch("/api/setup"))) as { sections: SetupSection[] };
  return body.sections;
}

export async function saveLink(link: {
  name: string;
  url: string;
  token_file: string;
  records?: string;
}): Promise<void> {
  await read(
    await fetch("/api/source", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(link),
    }),
  );
}

export async function fields(): Promise<SearchField[]> {
  const body = (await read(await fetch("/api/source/capabilities"))) as {
    search: SearchField[];
  };
  return body.search;
}

export async function search(filters: Record<string, string>): Promise<Hit[]> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value.trim()) params.set(key, value.trim());
  }
  const body = (await read(await fetch("/api/source/search?" + params))) as {
    hits: Hit[];
  };
  return body.hits;
}

export async function pull(ids: string[]): Promise<void> {
  await read(
    await fetch("/api/library/pull", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids }),
    }),
  );
}

export type ProjectField = { name: string; label: string };

export type ProjectSlot = {
  name: string;
  label: string;
  item: string;
  nested: boolean;
  fields: ProjectField[];
};

export type ProjectForm = {
  items: Record<string, { label: string; fields: ProjectField[] }>;
  hierarchy: {
    project: {
      label: string;
      item: string;
      fields: ProjectField[];
      contains: ProjectSlot[];
    };
  };
};

export type Subproject = {
  name: string;
  description: string;
  subprojects: Subproject[];
};

export type ProjectRecord = {
  id: string;
  name: string;
  description: string;
  subprojects: Subproject[];
  people: Record<string, string>[];
  active: boolean;
};

export async function projectForm(): Promise<ProjectForm> {
  return (await read(await fetch("/api/projects/form"))) as ProjectForm;
}

export async function projects(query = "", active?: boolean): Promise<ProjectRecord[]> {
  const params = new URLSearchParams();
  if (query.trim()) params.set("q", query.trim());
  if (active !== undefined) params.set("active", String(active));
  const body = (await read(await fetch("/api/projects?" + params))) as {
    projects: ProjectRecord[];
  };
  return body.projects;
}

export async function saveProject(project: Partial<ProjectRecord>): Promise<ProjectRecord> {
  return (await read(
    await fetch("/api/projects", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(project),
    }),
  )) as ProjectRecord;
}

export async function activateProject(id: string, active: boolean): Promise<ProjectRecord> {
  return (await read(
    await fetch("/api/projects/" + encodeURIComponent(id) + "/active", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ active }),
    }),
  )) as ProjectRecord;
}

export async function catalog(): Promise<Hit[]> {
  const body = (await read(await fetch("/api/local/catalog"))) as { hits: Hit[] };
  return body.hits;
}

export async function resource(id: string): Promise<Resource> {
  return (await read(await fetch("/api/local/resources/" + encodeURIComponent(id)))) as Resource;
}

export async function array(id: string, part: string, slice?: string): Promise<ArrayBuffer> {
  const params = slice ? "?slice=" + encodeURIComponent(slice) : "";
  const response = await fetch(
    `/api/local/array/${encodeURIComponent(id)}/${encodeURIComponent(part)}${params}`,
  );
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error((body as { detail?: string }).detail || response.statusText);
  }
  return response.arrayBuffer();
}
