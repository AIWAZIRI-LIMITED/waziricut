"""Decide what to keep. The result is plain JSON that a person or an AI agent can edit."""
import re
from difflib import SequenceMatcher

FILLERS = {"um", "umm", "uh", "uhh", "erm", "er", "hmm", "mm", "mhm", "ah"}
CUES = {("one", "more", "time"), ("let", "me", "try", "that", "again"), ("let", "me", "start", "again"),
        ("start", "again"), ("sorry",), ("again",), ("cut",), ("take", "two"), ("okay", "again")}
PHRASE_GAP = 0.6


def norm(text):
    return re.sub(r"[^\w']", "", text.lower())


def phrases(words):
    """Group words into phrases at sentence ends and pauses."""
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if nxt is None or nxt["start"] - w["end"] >= PHRASE_GAP or w["text"].endswith((".", "?", "!")):
            out.append(cur)
            cur = []
    return [{"id": n, "keep": True, "reason": "", "words": p} for n, p in enumerate(out, 1)]


def _tokens(phrase):
    return [t for t in (norm(w["text"]) for w in phrase["words"]) if t and t not in FILLERS]


def is_retake(earlier, later):
    """True when `later` restarts the line that `earlier` attempted."""
    a, b = _tokens(earlier), _tokens(later)
    if len(a) < 3 or len(b) < len(a) - 1:
        return False
    head = b[: len(a)]
    # Same opening word required, so parallel sentences are less likely to match.
    if a[:2] != head[:2] and a[0] != head[0]:
        return False
    return SequenceMatcher(None, a, head).ratio() >= 0.75


def plan(words):
    ps = phrases(words)
    for p in ps:
        t = _tokens(p)
        if not t:
            p.update(keep=False, reason="filler only")
        elif tuple(t) in CUES:
            p.update(keep=False, reason="retake cue")
    live = [p for p in ps if p["keep"]]
    for i, p in enumerate(live):
        for later in live[i + 1: i + 3]:
            if is_retake(p, later):
                p.update(keep=False, reason=f"retaken in phrase {later['id']}")
                break
    return ps


def text_of(phrase):
    return " ".join(w["text"] for w in phrase["words"])


def spoken(word):
    """What the speech model heard, even after the caption text was corrected."""
    return norm(word.get("heard", word["text"]))


def segments(phrase_list, duration, pad=0.12, max_pause=0.45):
    """Turn kept words into source time ranges, dropping fillers and long pauses."""
    every = [(w, p["keep"] and spoken(w) not in FILLERS) for p in phrase_list for w in p["words"]]
    segs, previous_kept = [], False
    for i, (w, keep) in enumerate(every):
        if not keep:
            previous_kept = False
            continue
        # Padding must never reach into a neighbouring word that was removed.
        left = every[i - 1][0]["end"] if i else 0.0
        right = every[i + 1][0]["start"] if i + 1 < len(every) else duration
        start = max(w["start"] - pad, min(left, w["start"]), 0.0)
        end = min(w["end"] + pad, max(right, w["end"]), duration)
        if previous_kept and w["start"] - segs[-1]["last_word_end"] <= max_pause:
            segs[-1]["end"] = end
        else:
            start = max(start, segs[-1]["end"]) if segs else start
            segs.append({"start": start, "end": end, "words": []})
        segs[-1]["last_word_end"] = w["end"]
        segs[-1]["words"].append(w)
        previous_kept = True
    return segs
