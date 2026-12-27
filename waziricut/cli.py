import argparse
import sys
from pathlib import Path

from . import media, pipeline, render, wer


def build(out, data, template, fit):
    result = pipeline.build(out, data, template, fit)
    print("\n".join(result["report"]))
    print(f"Video: {result['video']}")
    if not result["audio_ok"]:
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
    u = sub.add_parser("ui", help="open the editor in your browser")
    u.add_argument("--port", type=int, default=8765)
    u.add_argument("--home", help="where projects are stored (default ~/WaziriCut)")
    u.add_argument("--no-browser", action="store_true")
    w = sub.add_parser("wer", help="caption accuracy against a hand-typed transcript")
    w.add_argument("reference")
    w.add_argument("hypothesis")
    a = ap.parse_args(argv)

    try:
        if a.cmd == "wer":
            read = lambda p: Path(p).read_text(encoding="utf-8")
            print(f"Word error rate: {wer.wer(read(a.reference), read(a.hypothesis)):.1%}")
            return 0
        if a.cmd == "ui":
            from . import server
            server.serve(a.home, a.port, not a.no_browser)
            return 0
        if a.cmd == "render":
            out = Path(a.input)
            data = pipeline.load(out)
        else:
            source = Path(a.input).resolve()
            if not source.is_file():
                raise media.MediaError(f"No such file: {source}")
            out = Path(a.out or f"{source.stem}-edit")
            if (out / "cut.json").exists() and not a.force:
                raise media.MediaError(f"{out}/cut.json exists. Use `render` to keep your edits, or --force.")
            data = pipeline.analyse(source, out)
        build(out, data, a.template, a.fit)
        return 0
    except (media.MediaError, RuntimeError, ValueError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
