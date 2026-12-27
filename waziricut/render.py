"""Cut, crop to vertical, caption and normalise loudness in one FFmpeg pass."""
import re
from pathlib import Path

from .media import MediaError, run

W, H, FPS = 1080, 1920, 30
TARGET_LUFS = -14.0

# ASS colours are &HAABBGGRR.
TEMPLATES = {
    "clean": dict(size=72, text="&H00FFFFFF", active="&H00FFFFFF", outline="&H00101010",
                  border=1, width=5, upper=False, margin=420),
    "bold": dict(size=92, text="&H00FFFFFF", active="&H0000D7FF", outline="&H00000000",
                 border=1, width=8, upper=True, margin=560),
    "boxed": dict(size=68, text="&H00FFFFFF", active="&H0000E5FF", outline="&H30BD3800",
                  border=3, width=14, upper=False, margin=360),
}


def timeline(segs, fps=FPS):
    """Snap each range to whole frames and map its words onto the output clock."""
    cursor, cuts, words = 0.0, [], []
    for s in segs:
        start = round(s["start"] * fps) / fps
        end = max(round(s["end"] * fps) / fps, start + 1 / fps)
        cuts.append((start, end))
        for w in s["words"]:
            a = cursor + max(w["start"] - start, 0)
            b = cursor + min(w["end"] - start, end - start)
            words.append({"text": w["text"], "start": a, "end": max(b, a + 0.05)})
        cursor += end - start
    return cuts, words, cursor


def caption_groups(words, max_words=4, max_chars=22, max_gap=0.5):
    groups = []
    for w in words:
        g = groups[-1] if groups else None
        if (g and len(g) < max_words and w["start"] - g[-1]["end"] <= max_gap
                and len(" ".join(x["text"] for x in g + [w])) <= max_chars
                and not g[-1]["text"].endswith((".", "?", "!", ","))):
            g.append(w)
        else:
            groups.append([w])
    return groups


def _stamp(t):
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    return f"{h}:{m:02d}:{cs // 100:02d}.{cs % 100:02d}"


def _clean(text):
    return " ".join(text.split()).replace("\\", "").replace("{", "(").replace("}", ")")


def ass(words, template):
    t = TEMPLATES[template]
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: C,DejaVu Sans,{t['size']},{t['text']},{t['text']},{t['outline']},&H00000000,1,0,0,0,100,100,0,0,{t['border']},{t['width']},0,2,80,80,{t['margin']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    groups = caption_groups([w for w in words if w["text"].strip()])
    for gi, g in enumerate(groups):
        following = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else g[-1]["end"] + 0.3
        for i, w in enumerate(g):
            end = g[i + 1]["start"] if i + 1 < len(g) else min(g[-1]["end"] + 0.3, following)
            parts = []
            for j, x in enumerate(g):
                s = _clean(x["text"].upper() if t["upper"] else x["text"])
                colour = t["active"] if j == i else t["text"]
                parts.append(f"{{\\c&H{colour[4:]}&}}{s}")
            lines.append(f"Dialogue: 0,{_stamp(w['start'])},{_stamp(max(end, w['start'] + 0.02))},C,,0,0,0,,{' '.join(parts)}")
    return head + "\n".join(lines) + "\n"


def render(source, segs, out_dir, template="bold", fit="crop"):
    if not segs:
        raise MediaError("Nothing left to keep. Check cut.json.")
    out_dir = Path(out_dir)
    cuts, words, length = timeline(segs)
    (out_dir / "captions.ass").write_text(ass(words, template), encoding="utf-8")

    n = len(cuts)
    graph = [f"[0:v]fps={FPS},split={n}" + "".join(f"[iv{i}]" for i in range(n))]
    for i, (a, b) in enumerate(cuts):
        graph.append(f"[iv{i}]trim=start={a:.4f}:end={b:.4f},setpts=PTS-STARTPTS[v{i}]")
    graph.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[cv]")
    graph += _audio_graph(cuts)
    if fit == "crop":
        graph.append(f"[cv]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1[fv]")
    else:  # blur: keep the whole picture over a blurred copy of itself
        graph.append(f"[cv]split[x][y];[x]scale={W}:{H}:force_original_aspect_ratio=increase,"
                     f"crop={W}:{H},boxblur=30:2[bg];[y]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
                     f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[fv]")
    # A relative name with cwd=out_dir avoids FFmpeg filter path escaping.
    graph.append("[fv]ass=captions.ass[vout]")
    # Single-pass loudnorm muted speech in testing, so measure first and apply one fixed gain.
    gain = TARGET_LUFS - _loudness(source, cuts, out_dir, "anull")
    # The limiter shaves peaks and lowers loudness, so measure its output and correct once.
    gain += TARGET_LUFS - _loudness(source, cuts, out_dir, _level(gain))
    graph.append(f"[ca]{_level(gain)},aresample=48000[aout]")
    _ffmpeg(source, graph, out_dir, ["-map", "[vout]", "-map", "[aout]", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart", "video.mp4"])
    return out_dir / "video.mp4", length


def _ffmpeg(source, graph, out_dir, output, level="error"):
    (out_dir / "filters.txt").write_text(";\n".join(graph), encoding="utf-8")
    return run(["ffmpeg", "-y", "-v", level, "-nostats", "-i", str(Path(source).resolve()),
                "-/filter_complex" if _new_ffmpeg() else "-filter_complex_script", "filters.txt",
                *output], cwd=out_dir)


def _level(gain):
    return f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false"


def _loudness(source, cuts, out_dir, chain):
    """Integrated loudness of the joined audio after `chain`."""
    graph = _audio_graph(cuts) + [f"[ca]{chain},ebur128=framelog=verbose[m]"]
    log = _ffmpeg(source, graph, out_dir, ["-map", "[m]", "-f", "null", "-"], level="info").stderr.decode()
    found = re.findall(r"^\s+I:\s+(-?[\d.]+) LUFS", log, re.M)
    if not found or float(found[-1]) <= -60:
        raise MediaError("Could not measure the loudness of the speech.")
    return float(found[-1])


def _audio_graph(cuts):
    n = len(cuts)
    graph = [f"[0:a]aresample=async=1:first_pts=0,asplit={n}" + "".join(f"[ia{i}]" for i in range(n))]
    for i, (a, b) in enumerate(cuts):
        fade = min(0.015, (b - a) / 4)
        graph.append(f"[ia{i}]atrim=start={a:.4f}:end={b:.4f},asetpts=PTS-STARTPTS,"
                     f"afade=t=in:d={fade:.3f},afade=t=out:st={b - a - fade:.4f}:d={fade:.3f}[a{i}]")
    graph.append("".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[ca]")
    return graph


def _new_ffmpeg():
    first = run(["ffmpeg", "-version"]).stdout.decode().split()[2]
    major = first.lstrip("n").split(".")[0]
    return major.isdigit() and int(major) >= 7
