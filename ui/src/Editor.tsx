import { useEffect, useRef, useState } from "react";
import { api, Phrase, Project } from "./api";

type Props = { project: Project; busy: boolean; onChange: (p: Project) => void; onError: (m: string) => void };

const STYLES = [["bold", "Bold"], ["clean", "Clean"], ["boxed", "Boxed"]];
const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const why = (r: string) =>
  r.startsWith("retaken") ? "You said this again" : r === "filler only" ? "Only a filler word" : r === "retake cue" ? "Retake cue" : "";

export default function Editor({ project, busy, onChange, onError }: Props) {
  const [phrases, setPhrases] = useState<Phrase[]>(project.phrases!);
  const [template, setTemplate] = useState(project.template);
  const [fit, setFit] = useState(project.fit);
  const [dirty, setDirty] = useState(false);
  const [editing, setEditing] = useState<number | null>(null);
  const player = useRef<HTMLVideoElement>(null);
  const stopAt = useRef<number | null>(null);

  const change = (id: number, update: (p: Phrase) => Phrase) => {
    setPhrases((list) => list.map((p) => (p.id === id ? update(p) : p)));
    setDirty(true);
  };

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const listen = (p: Phrase) => {
    const video = player.current!;
    video.closest("details")!.open = true;
    video.scrollIntoView({ block: "nearest" });
    video.currentTime = p.start;
    stopAt.current = p.end + 0.15;
    video.play().catch(() => onError("Your browser cannot play this recording's format. Editing still works."));
  };

  const make = async () => {
    onError("");
    try {
      onChange(await api.render(project.id, phrases, template, fit));
      setDirty(false);
    } catch (e) {
      onError((e as Error).message);
    }
  };

  const kept = phrases.filter((p) => p.keep).length;

  return (
    <div className="editor">
      <section aria-label="Transcript">
        <p className="hint">{kept} of {phrases.length} lines kept. Untick a line to cut it.</p>
        <ol>
          {phrases.map((p) => (
            <li key={p.id} className={p.keep ? "" : "cut"}>
              <input type="checkbox" aria-label={`Keep line ${p.id}`} checked={p.keep}
                onChange={(e) => change(p.id, (x) => ({ ...x, keep: e.target.checked, reason: "" }))} />
              <button className="time" title="Play this line from your recording" onClick={() => listen(p)}>
                ▶ {clock(p.start)}
              </button>
              <div className="text">
                {editing === p.id ? (
                  <div className="words">
                    {p.words.map((w, i) => (
                      <input key={i} value={w.text} size={Math.max(w.text.length, 3)} maxLength={80}
                        aria-label={`Word ${i + 1} of line ${p.id}`}
                        onKeyDown={(e) => e.key === "Enter" && setEditing(null)}
                        onChange={(e) => change(p.id, (x) => ({
                          ...x, words: x.words.map((y, j) => (j === i ? { ...y, text: e.target.value } : y)),
                        }))} />
                    ))}
                  </div>
                ) : (
                  <span>
                    {p.words.map((w, i) => (
                      <span key={i} className={w.filler ? "filler" : ""}>{w.text} </span>
                    ))}
                  </span>
                )}
                {!p.keep && why(p.reason) && <em>{why(p.reason)}</em>}
              </div>
              <button className="link" onClick={() => setEditing(editing === p.id ? null : p.id)}>
                {editing === p.id ? "Done" : "Fix words"}
              </button>
            </li>
          ))}
        </ol>
      </section>

      <section className="side" aria-label="Video">
        <div className="controls">
          <label>Caption style
            <select value={template} onChange={(e) => { setTemplate(e.target.value); setDirty(true); }}>
              {STYLES.map(([v, n]) => <option key={v} value={v}>{n}</option>)}
            </select>
          </label>
          <label>Framing
            <select value={fit} onChange={(e) => { setFit(e.target.value); setDirty(true); }}>
              <option value="crop">Fill the screen</option>
              <option value="blur">Show the whole picture</option>
            </select>
          </label>
          <button className="primary" onClick={make} disabled={busy || kept === 0}>
            {busy ? "Working…" : dirty || !project.video ? "Update video" : "Make again"}
          </button>
        </div>

        {project.video && (
          <>
            {dirty && <p className="stale">The video below does not include your latest changes.</p>}
            <video className="result" src={project.video} controls playsInline />
            <a className="download" href={`${project.video}&download=true`}>Download video</a>
          </>
        )}
        <details>
          <summary>Original recording</summary>
          <video ref={player} src={`/api/projects/${project.id}/source`} controls playsInline
            onTimeUpdate={(e) => {
              if (stopAt.current !== null && e.currentTarget.currentTime >= stopAt.current) {
                e.currentTarget.pause();
                stopAt.current = null;
              }
            }} />
        </details>
        {project.report && (
          <details><summary>Render report</summary><pre>{project.report.join("\n")}</pre></details>
        )}
      </section>
    </div>
  );
}
