"""Thin wrappers around FFmpeg."""
import json
import subprocess

import numpy as np

SR = 16000


class MediaError(RuntimeError):
    pass


def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, **kw)
    if p.returncode != 0:
        raise MediaError(p.stderr.decode(errors="replace")[-1500:] or f"{cmd[0]} failed")
    return p


def probe(path):
    out = run(["ffprobe", "-v", "error", "-print_format", "json",
               "-show_streams", "-show_format", str(path)]).stdout
    info = json.loads(out)
    kinds = {s["codec_type"] for s in info["streams"]}
    if "audio" not in kinds:
        raise MediaError("The recording has no audio track.")
    if "video" not in kinds:
        raise MediaError("The recording has no video track.")
    return {"duration": float(info["format"]["duration"])}


def load_audio(path):
    """Mono 16 kHz float samples, on the same clock as the file."""
    raw = run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-af", "aresample=async=1:first_pts=0",
               "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0


def audio_match(source, video, cuts, step=0.1):
    """Correlation between the loudness shape of the kept source audio and the rendered audio."""
    src, out = load_audio(source), load_audio(video)
    want = np.concatenate([src[int(a * SR):int(b * SR)] for a, b in cuts])

    def shape(x):
        h = int(SR * step)
        n = len(x) // h
        return np.sqrt(np.square(x[: n * h].reshape(n, h)).mean(axis=1))

    a, b = shape(want), shape(out)
    n = min(len(a), len(b))
    if n < 3 or a[:n].std() == 0 or b[:n].std() == 0:
        return 0.0
    return float(np.corrcoef(a[:n], b[:n])[0, 1])
