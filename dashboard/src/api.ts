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

export type Placement = {
  project_id: string;
  project: string;
  path: string[];
  subproject: string;
};

export async function assignments(): Promise<Record<string, Placement[]>> {
  const body = (await read(await fetch("/api/assignments"))) as {
    assignments: Record<string, Placement[]>;
  };
  return body.assignments;
}

export async function assignScans(
  ids: string[],
  projectId: string,
  path: string[],
): Promise<Record<string, Placement[]>> {
  const body = (await read(
    await fetch("/api/assignments", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids, project_id: projectId, path }),
    }),
  )) as { assignments: Record<string, Placement[]> };
  return body.assignments;
}

export async function removeScans(
  ids: string[],
  projectId: string,
): Promise<Record<string, Placement[]>> {
  const body = (await read(
    await fetch("/api/assignments", {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids, project_id: projectId }),
    }),
  )) as { assignments: Record<string, Placement[]> };
  return body.assignments;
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

export type CardField = { name: string; label: string };

export type CardForm = {
  title: string;
  title_label: string;
  fields: CardField[];
  visual: { array: string; part: string; role: string; crop: { height: number; width: number } } | null;
};

export async function card(): Promise<CardForm> {
  return (await read(await fetch("/api/card"))) as CardForm;
}

export type InspectElement = {
  label: string;
  energy: number;
  edge: number | null;
  edge_label: string;
};

export type InspectTag = { name: string; description: string };

export type MaskClass = { name: string; label: string; value: number };

export type ReviewOption = { name: string; label: string };

export type ReviewSection = {
  name: string;
  label: string;
  choice: "one" | "many";
  options: ReviewOption[];
};

export type ReviewRecord = { sections: Record<string, string[]>; note: string };

export type InspectPrecrop = { top: number; left: number; bottom: number; right: number };

export type InspectForm = {
  energy_units: "keV" | "eV";
  elements: InspectElement[];
  precrop: InspectPrecrop;
  tags: InspectTag[];
  classes: MaskClass[];
  review: ReviewSection[];
  rejected: { label: string; reason: string }[];
};

export const NO_PRECROP: InspectPrecrop = { top: 0, left: 0, bottom: 0, right: 0 };

export async function inspectForm(): Promise<InspectForm> {
  return (await read(await fetch("/api/inspect"))) as InspectForm;
}

export async function review(id: string): Promise<ReviewRecord> {
  return (await read(await fetch(`/api/local/review/${encodeURIComponent(id)}`))) as ReviewRecord;
}

export async function saveReview(id: string, record: ReviewRecord): Promise<ReviewRecord> {
  return (await read(await fetch(`/api/local/review/${encodeURIComponent(id)}`, {
    method: "PUT",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(record),
  }))) as ReviewRecord;
}

export async function catalog(): Promise<Hit[]> {
  const body = (await read(await fetch("/api/local/catalog"))) as { hits: Hit[] };
  return body.hits;
}

export async function resource(id: string): Promise<Resource> {
  return (await read(await fetch("/api/local/resources/" + encodeURIComponent(id)))) as Resource;
}

export async function array(
  id: string,
  part: string,
  slice?: string,
  signal?: AbortSignal,
): Promise<ArrayBuffer> {
  const params = slice ? "?slice=" + encodeURIComponent(slice) : "";
  const response = await fetch(
    `/api/local/array/${encodeURIComponent(id)}/${encodeURIComponent(part)}${params}`,
    { signal },
  );
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error((body as { detail?: string }).detail || response.statusText);
  }
  return response.arrayBuffer();
}

export type StoredClassifier = {
  name: string;
  slug: string;
  scan_id: string;
  classes: string[];
  channels: number;
  threshold: number;
  sigma: number;
  dilate: number;
};

export type MaskRegion = { class: string; points: { row: number; col: number }[] };

export type FittedMask = {
  height: number;
  width: number;
  threshold: number;
  intercept: number;
  classes: string[];
  weights: string;
  score: Float32Array;
  name?: string;
  sigma?: number;
  dilate?: number;
};

export async function classifiers(): Promise<StoredClassifier[]> {
  const body = (await read(await fetch("/api/classifiers"))) as { classifiers: StoredClassifier[] };
  return body.classifiers;
}

export async function fitClassifier(id: string, regions: MaskRegion[]): Promise<FittedMask> {
  const body = (await read(await fetch(`/api/local/classifier/${encodeURIComponent(id)}/fit`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ regions }),
  }))) as Omit<FittedMask, "score"> & { score: string };
  return { ...body, score: decodeFloats(body.score) };
}

export async function saveClassifier(
  id: string,
  fitted: Pick<FittedMask, "weights" | "intercept" | "threshold"> & { sigma: number; dilate: number },
  name: string,
): Promise<{ slug: string; name: string; scan_id: string }> {
  return (await read(await fetch(`/api/local/classifier/${encodeURIComponent(id)}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ name, ...fitted }),
  }))) as { slug: string; name: string; scan_id: string };
}

export async function applyClassifier(id: string, scanId: string, slug: string): Promise<FittedMask> {
  const body = (await read(await fetch(`/api/local/classifier/${encodeURIComponent(id)}/apply`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ scan_id: scanId, slug }),
  }))) as Omit<FittedMask, "score" | "weights" | "intercept"> & { score: string };
  return { ...body, weights: "", intercept: 0, score: decodeFloats(body.score) };
}

export async function saveMask(id: string, height: number, width: number, labels: Uint8Array): Promise<void> {
  await read(await fetch(`/api/local/mask/${encodeURIComponent(id)}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ height, width, labels: encodeBytes(labels) }),
  }));
}

function decodeFloats(payload: string): Float32Array {
  const bytes = Uint8Array.from(atob(payload), (char) => char.charCodeAt(0));
  return new Float32Array(bytes.buffer, bytes.byteOffset, bytes.byteLength / 4);
}

function encodeBytes(bytes: Uint8Array): string {
  let text = "";
  for (let i = 0; i < bytes.length; i += 1) text += String.fromCharCode(bytes[i]);
  return btoa(text);
}
