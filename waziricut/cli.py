import argparse
import json
import sys
import time
from pathlib import Path

from . import media, plan, render, transcribe, wer


def write_review(out, data):
    lines = ["# Transcript and cut",
             "Change \"keep\" in cut.json, then run: waziricut render <this folder>", ""]
    for p in data["phrases"]:
        mark = "KEEP" if p["keep"] else f"CUT ({p['reason'] or 'removed by hand'})"
        lines.append(f"{p['id']:>3}. [{p['words'][0]['start']:7.2f}s] {mark}: {plan.text_of(p)}")
    (out / "transcript.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def build(out, data, template, fit):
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
    print("\n".join(report))
    print(f"Video: {video}")
    if match < 0.9:
        raise media.MediaError("The rendered audio does not match the recording.")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="waziricut")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("edit", "render"):
        s = sub.add_parser(name)
        s.add_argument("input", help="recording (edit) or output folder (render)")
        s.add_argument("--template", choices=sorted(render.TEMPLATES), default="bold")
        s.add_argument("--fit", choices=("crop", "blur"), default="crop")
        if name == "edit":
            s.add_argument("-o", "--out")
            s.add_argument("--force", action="store_true", help="overwrite an existing cut.json")
    w = sub.add_parser("wer", help="caption accuracy against a hand-typed transcript")
    w.add_argument("reference")
    w.add_argument("hypothesis")
    a = ap.parse_args(argv)

    try:
        if a.cmd == "wer":
            read = lambda p: Path(p).read_text(encoding="utf-8")
            print(f"Word error rate: {wer.wer(read(a.reference), read(a.hypothesis)):.1%}")
            return 0
        if a.cmd == "render":
            out = Path(a.input)
            data = json.loads((out / "cut.json").read_text(encoding="utf-8"))
        else:
            source = Path(a.input).resolve()
            if not source.is_file():
                raise media.MediaError(f"No such file: {source}")
            out = Path(a.out or f"{source.stem}-edit")
            if (out / "cut.json").exists() and not a.force:
                raise media.MediaError(f"{out}/cut.json exists. Use `render` to keep your edits, or --force.")
            duration = media.probe(source)["duration"]
            words = transcribe.transcribe(media.load_audio(source))
            if not words:
                raise media.MediaError("No speech was found in the recording.")
            out.mkdir(parents=True, exist_ok=True)
            data = {"source": str(source), "duration": duration, "phrases": plan.plan(words)}
            (out / "cut.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
            (out / "heard.txt").write_text(" ".join(w["text"] for w in words) + "\n", encoding="utf-8")
        build(out, data, a.template, a.fit)
        return 0
    except (media.MediaError, RuntimeError, ValueError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
