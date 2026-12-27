export type Word = { text: string; filler: boolean };
export type Phrase = { id: number; keep: boolean; reason: string; start: number; end: number; words: Word[] };
export type Project = {
  id: string;
  name: string;
  job: { state: "queued" | "transcribing" | "rendering" | "done" | "error"; error?: string };
  template: string;
  fit: string;
  phrases: Phrase[] | null;
  video: string | null;
  report: string[] | null;
};

async function call<T>(url: string, init: RequestInit = {}): Promise<T> {
  const headers = { "x-waziricut": "1", ...init.headers };
  const res = await fetch(url, { ...init, headers }).catch(() => {
    throw new Error("Cannot reach WaziriCut. Is it still running?");
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Something went wrong.");
  return body as T;
}

export const api = {
  list: () => call<{ id: string; name: string }[]>("/api/projects"),
  get: (id: string) => call<Project>(`/api/projects/${id}`),
  remove: (id: string) => call(`/api/projects/${id}`, { method: "DELETE" }),
  upload(file: File) {
    const form = new FormData();
    form.append("file", file);
    return call<Project>("/api/projects", { method: "POST", body: form });
  },
  render(id: string, phrases: Phrase[], template: string, fit: string) {
    return call<Project>(`/api/projects/${id}/render`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        template,
        fit,
        phrases: phrases.map((p) => ({ id: p.id, keep: p.keep, words: p.words.map((w) => w.text) })),
      }),
    });
  },
};
