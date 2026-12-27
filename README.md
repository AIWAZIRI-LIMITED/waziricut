# WaziriCut (working name)

Prototype from the AIWAZIRI product plan: a talking-head recording goes in, a captioned
1080x1920 video comes out. It runs on your computer and uploads nothing.

## Setup

Needs Python 3.10+, FFmpeg with libass, and the DejaVu Sans font.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
./scripts/get-model.sh
```

## Use

```bash
waziricut edit lesson.mp4 -o lesson-edit          # --template clean|bold|boxed, --fit crop|blur
waziricut render lesson-edit                      # after changing "keep" in cut.json
waziricut wer typed-by-hand.txt lesson-edit/heard.txt   # caption error rate
```

The output folder holds `video.mp4`, `transcript.txt`, `cut.json` (the editable cut),
`heard.txt` and `report.txt`. Use the same `--template` and `--fit` when you re-render.

## What it removes

Filler words, pauses over 0.45s, spoken retake cues ("one more time") and earlier
attempts at a line that is then repeated. These are rules, not AI judgement. Read
`transcript.txt` before publishing. An AI agent can make the call instead by editing
`keep` in `cut.json`.

## Limits

- English only. The speech model has no Hausa.
- `--fit crop` keeps the centre of a landscape picture. It does not follow the speaker.
- Captions cannot be corrected yet, except by editing word text in `cut.json`.
- Linux tested. Windows and macOS untried.

## Tests

```bash
python -m unittest discover -s tests
```
