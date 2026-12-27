"""Speech to timed words. Swap this module to support another model or language."""
import os
from pathlib import Path

import numpy as np

from .media import SR

MODEL_NAME = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
MODEL_URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{MODEL_NAME}.tar.bz2"


def model_dir():
    d = Path(os.environ.get("WAZIRICUT_MODEL") or Path.home() / ".cache/waziricut" / MODEL_NAME)
    if not (d / "tokens.txt").exists():
        raise RuntimeError(f"Speech model not found at {d}. Run scripts/get-model.sh, "
                           "or set WAZIRICUT_MODEL to the model folder.")
    return d


def chunks(audio, longest=28.0, shortest=15.0):
    """Split long audio at its quietest points so no word is cut in half."""
    start, frame = 0, int(SR * 0.05)
    while len(audio) - start > longest * SR:
        lo, hi = start + int(shortest * SR), start + int(longest * SR)
        window = audio[lo:hi]
        n = len(window) // frame
        energy = np.square(window[: n * frame].reshape(n, frame)).mean(axis=1)
        cut = lo + int(energy.argmin()) * frame + frame // 2
        yield start / SR, audio[start:cut]
        start = cut
    yield start / SR, audio[start:]


def words_from_tokens(tokens, times, durations, offset=0.0):
    words = []
    for tok, t, d in zip(tokens, times, durations):
        begin, end = offset + t, offset + t + max(d, 0.08)
        is_punct = not any(c.isalnum() for c in tok)
        if words and (not tok.startswith(" ") or is_punct):
            words[-1]["text"] += tok.strip()
            if not is_punct:
                words[-1]["end"] = end
        elif not is_punct:
            words.append({"text": tok.strip(), "start": begin, "end": end})
    return words


def transcribe(audio):
    import sherpa_onnx

    d = model_dir()
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=str(d / "encoder.int8.onnx"), decoder=str(d / "decoder.int8.onnx"),
        joiner=str(d / "joiner.int8.onnx"), tokens=str(d / "tokens.txt"),
        model_type="nemo_transducer", num_threads=min(4, os.cpu_count() or 1))
    words = []
    for offset, part in chunks(audio):
        stream = rec.create_stream()
        stream.accept_waveform(SR, part)
        rec.decode_stream(stream)
        r = stream.result
        words += words_from_tokens(r.tokens, r.timestamps, r.durations, offset)
    for a, b in zip(words, words[1:]):
        a["end"] = min(a["end"], b["start"])
    return words
