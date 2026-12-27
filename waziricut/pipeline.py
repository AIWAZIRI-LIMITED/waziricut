"""The edit steps shared by the command line and the web screen."""
import json
import time
from pathlib import Path

from . import media, plan, render, transcribe


def save(out, data):
    """Write cut.json through a temporary file so a crash never leaves half a file."""
    tmp = Path(out) / "cut.json.tmp"
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(Path(out) / "cut.json")


def load(out):
    return json.loads((Path(out) / "cut.json").read_text(encoding="utf-8"))


def analyse(source, out):
    """Transcribe the recording and write the first cut."""
    out = Path(out)
    source = Path(source).resolve()
    duration = media.probe(source)["duration"]
    words = transcribe.transcribe(media.load_audio(source))
    if not words:
        raise media.MediaError("No speech was found in the recording.")
    out.mkdir(parents=True, exist_ok=True)
    data = {"source": str(source), "duration": duration, "phrases": plan.plan(words)}
    save(out, data)
    (out / "heard.txt").write_text(" ".join(w["text"] for w in words) + "\n", encoding="utf-8")
    return data


def write_review(out, data):
    lines = ["# Transcript and cut",
             "Change \"keep\" in cut.json, then run: waziricut render <this folder>", ""]
    for p in data["phrases"]:
        mark = "KEEP" if p["keep"] else f"CUT ({p['reason'] or 'removed by hand'})"
        lines.append(f"{p['id']:>3}. [{p['words'][0]['start']:7.2f}s] {mark}: {plan.text_of(p)}")
    (out / "transcript.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def build(out, data, template="bold", fit="crop"):
    """Render the video, check it and write the report."""
    out = Path(out)
    started = time.time()
    segs = plan.segments(data["phrases"], data["duration"])
    video, length = render.render(data["source"], segs, out, template, fit)
    write_review(out, data)
    actual = media.probe(video)["duration"]
    match = media.audio_match(data["source"], video, render.timeline(segs)[0])
    removed = [p for p in data["phrases"] if not p["keep"]]
    report = [f"Source length: {data['duration']:.1f}s", f"Output length: {actual:.1f}s",
              f"Cuts joined: {len(segs)}", f"Phrases removed: {len(removed)}",
              *[f"  - {p['id']}: {plan.text_of(p)} ({p['reason'] or 'removed by hand'})" for p in removed],
              f"Render time: {time.time() - started:.0f}s",
              f"Length check: {'ok' if abs(actual - length) < 0.25 else f'MISMATCH, expected {length:.2f}s'}",
              f"Audio check: {'ok' if match >= 0.9 else 'FAILED, listen before using this video'} ({match:.2f})"]
    (out / "report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    return {"video": video, "report": report, "length": actual, "audio_ok": match >= 0.9}
