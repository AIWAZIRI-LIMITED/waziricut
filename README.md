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

## Use in the browser

```bash
waziricut ui
```

This opens `http://127.0.0.1:8765`. Add a recording, untick lines to cut them, fix caption
words, pick a style, then press "Update video" and download it. Projects are kept in
`~/WaziriCut`. Only this computer can reach the page, and it has no sign-in, so do not
expose the port to a network.

## Use from the command line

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
- On screen you can correct words, but not add or remove them.
- Some browsers cannot play the original recording (for example iPhone HEVC files).
  Editing and the finished video still work.
- Linux tested. Windows and macOS untried.

## Working on the screen

The React source is in `ui/`. The built files in `waziricut/web/` are committed, so users
do not need Node. After changing the source:

```bash
cd ui && npm ci && npm run build
```

## Tests

```bash
pip install -e ".[test]"
python -m unittest discover -s tests
```
