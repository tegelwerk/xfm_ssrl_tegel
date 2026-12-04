export type SearchField = { name: string; label: string };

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

export async function connect(url: string, token: string): Promise<void> {
  await read(
    await fetch("/api/source", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, token }),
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
