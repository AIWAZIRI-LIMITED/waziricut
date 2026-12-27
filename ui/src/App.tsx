import { useCallback, useEffect, useState } from "react";
import { api, Project } from "./api";
import Editor from "./Editor";

const BUSY = ["queued", "transcribing", "rendering"];
const STATUS: Record<string, string> = {
  queued: "Waiting to start…",
  transcribing: "Listening to your recording…",
  rendering: "Making your video…",
};

export default function App() {
  const [list, setList] = useState<{ id: string; name: string }[]>([]);
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState("");
  const [uploading, setUploading] = useState(false);

  const fail = useCallback((e: unknown) => setError((e as Error).message), []);
  const refresh = useCallback(() => api.list().then(setList, fail), [fail]);
  useEffect(() => void refresh(), [refresh]);

  const busy = !!project && BUSY.includes(project.job.state);
  useEffect(() => {
    if (!busy) return;
    let live = true;
    const timer = setInterval(() => api.get(project!.id).then((p) => live && setProject(p), fail), 1000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [busy, project?.id, fail]);

  const upload = async (file?: File) => {
    if (!file) return;
    setError("");
    setUploading(true);
    try {
      setProject(await api.upload(file));
      refresh();
    } catch (e) {
      fail(e);
    } finally {
      setUploading(false);
    }
  };

  const open = (id: string) => {
    setError("");
    api.get(id).then(setProject, fail);
  };

  const remove = async () => {
    if (!project || !confirm(`Delete "${project.name}" and its video? This cannot be undone.`)) return;
    try {
      await api.remove(project.id);
      setProject(null);
      refresh();
    } catch (e) {
      fail(e);
    }
  };

  return (
    <div className="app">
      <aside>
        <h1>WaziriCut</h1>
        <label
          className="drop"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            upload(e.dataTransfer.files[0]);
          }}
        >
          <strong>{uploading ? "Copying…" : "New recording"}</strong>
          <span>Click or drop a video here</span>
          <input type="file" accept="video/*,.mkv" disabled={uploading}
            onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
        </label>
        <nav aria-label="Your recordings">
          {list.map((p) => (
            <button key={p.id} className={p.id === project?.id ? "on" : ""} onClick={() => open(p.id)}>
              {p.name}
            </button>
          ))}
        </nav>
        <p className="note">Your videos stay on this computer. English only for now.</p>
      </aside>
      <main>
        {error && <p className="error" role="alert">{error}</p>}
        {!project && (
          <div className="empty">
            <h2>Record yourself talking. Get a captioned video.</h2>
            <p>Add a recording on the left. Retakes, fillers and long pauses are removed for you, and you can change any choice.</p>
          </div>
        )}
        {project && (
          <>
            <header>
              <h2>{project.name}</h2>
              <button className="link" onClick={remove} disabled={busy}>Delete</button>
            </header>
            {busy && <p className="status" role="status">{STATUS[project.job.state]}</p>}
            {project.job.state === "error" && <p className="error" role="alert">{project.job.error}</p>}
            {project.phrases && (
              <Editor key={project.id} project={project} busy={busy} onChange={setProject} onError={setError} />
            )}
          </>
        )}
      </main>
    </div>
  );
}
