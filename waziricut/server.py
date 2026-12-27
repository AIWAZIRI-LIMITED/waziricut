"""Local web screen. It listens on this computer only."""
import logging
import os
import re
import shutil
import threading
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import pipeline, plan, render

WEB = Path(__file__).parent / "web"
VIDEO_TYPES = {".mp4", ".mov", ".m4v", ".mkv", ".webm"}
MAX_UPLOAD = 4 * 1024**3
ID = re.compile(r"^[0-9a-f]{12}$")
log = logging.getLogger("waziricut")


class Edit(BaseModel):
    id: int
    keep: bool
    words: list[str] = Field(max_length=2000)


class RenderRequest(BaseModel):
    phrases: list[Edit]
    template: str
    fit: str


def create_app(home=None):
    home = Path(home or Path.home() / "WaziriCut").expanduser()
    home.mkdir(parents=True, exist_ok=True)
    jobs, lock = {}, threading.Lock()
    worker = ThreadPoolExecutor(max_workers=1)  # one heavy job at a time

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    # Refuse other host names, so a website cannot reach this server by DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def same_page_only(request: Request, call_next):
        # Other websites cannot set this header without a CORS preflight, which we never approve.
        if request.method not in ("GET", "HEAD") and request.headers.get("x-waziricut") != "1":
            return JSONResponse({"detail": "Request refused."}, status_code=403)
        return await call_next(request)

    def folder(pid):
        if not ID.match(pid) or not (home / pid).is_dir():
            raise HTTPException(404, "Project not found.")
        return home / pid

    def busy(pid):
        return jobs.get(pid, {}).get("state") in ("queued", "transcribing", "rendering")

    def start(pid, work):
        def run():
            try:
                work(lambda state: jobs.__setitem__(pid, {"state": state}))
                jobs[pid] = {"state": "done"}
            except Exception as e:  # shown to the user on the page
                log.exception("Job failed for %s", pid)
                jobs[pid] = {"state": "error", "error": str(e)[-600:]}

        jobs[pid] = {"state": "queued"}
        worker.submit(run)

    def describe(pid):
        out = folder(pid)
        name = (out / "name.txt").read_text(encoding="utf-8") if (out / "name.txt").exists() else pid
        job = jobs.get(pid)
        info = {"id": pid, "name": name, "job": job or {"state": "done"},
                "template": "bold", "fit": "crop", "phrases": None, "video": None, "report": None}
        if (out / "cut.json").exists():
            data = pipeline.load(out)
            info.update(template=data.get("template", "bold"), fit=data.get("fit", "crop"))
            info["phrases"] = [{
                "id": p["id"], "keep": p["keep"], "reason": p["reason"],
                "start": p["words"][0]["start"], "end": p["words"][-1]["end"],
                "words": [{"text": w["text"], "filler": plan.spoken(w) in plan.FILLERS} for w in p["words"]],
            } for p in data["phrases"]]
        elif not job:
            info["job"] = {"state": "error", "error": "This upload was interrupted. Delete it and upload again."}
        video = out / "video.mp4"
        if video.exists() and not busy(pid):
            info["video"] = f"/api/projects/{pid}/video?v={video.stat().st_mtime_ns}"
            if (out / "report.txt").exists():
                info["report"] = (out / "report.txt").read_text(encoding="utf-8").splitlines()
        return info

    @app.get("/api/projects")
    def projects():
        dirs = sorted((d for d in home.iterdir() if d.is_dir() and ID.match(d.name)),
                      key=lambda d: d.stat().st_mtime, reverse=True)
        return [{"id": d.name, "name": describe(d.name)["name"]} for d in dirs]

    @app.get("/api/projects/{pid}")
    def project(pid: str):
        return describe(pid)

    @app.post("/api/projects")
    def upload(file: UploadFile):
        name = Path(file.filename or "recording").name[:120]
        suffix = Path(name).suffix.lower()
        if suffix not in VIDEO_TYPES:
            raise HTTPException(400, "Choose an MP4, MOV, M4V, MKV or WebM video.")
        if (file.size or 0) > MAX_UPLOAD:
            raise HTTPException(413, "The recording is larger than 4 GB.")
        pid = uuid.uuid4().hex[:12]
        out = home / pid
        out.mkdir()
        (out / "name.txt").write_text(name, encoding="utf-8")
        source = out / f"source{suffix}"
        with source.open("wb") as f:
            shutil.copyfileobj(file.file, f)

        def work(state):
            state("transcribing")
            data = pipeline.analyse(source, out)
            state("rendering")
            check(pipeline.build(out, data))

        start(pid, work)
        return describe(pid)

    def check(result):
        if not result["audio_ok"]:
            raise RuntimeError("The rendered audio does not match the recording. Listen before using it.")

    @app.post("/api/projects/{pid}/render")
    def rerender(pid: str, req: RenderRequest):
        out = folder(pid)
        if req.template not in render.TEMPLATES or req.fit not in ("crop", "blur"):
            raise HTTPException(400, "Unknown style or framing.")
        with lock:
            if busy(pid):
                raise HTTPException(409, "This project is still working.")
            if not (out / "cut.json").exists():
                raise HTTPException(409, "There is no transcript yet.")
            data = pipeline.load(out)
            edits = {e.id: e for e in req.phrases}
            for p in data["phrases"]:
                e = edits.get(p["id"])
                if e is None:
                    continue
                if len(e.words) != len(p["words"]) or any(len(w) > 80 for w in e.words):
                    raise HTTPException(400, f"Line {p['id']} does not match the transcript.")
                if e.keep != p["keep"]:
                    p.update(keep=e.keep, reason="")
                for word, text in zip(p["words"], e.words):
                    text = " ".join(text.split())
                    if text != word["text"]:
                        word.setdefault("heard", word["text"])
                        word["text"] = text
            if not any(p["keep"] for p in data["phrases"]):
                raise HTTPException(400, "Keep at least one line.")
            data.update(template=req.template, fit=req.fit)
            pipeline.save(out, data)

            def work(state):
                state("rendering")
                (out / "video.mp4").unlink(missing_ok=True)
                check(pipeline.build(out, data, req.template, req.fit))

            start(pid, work)
        return describe(pid)

    @app.delete("/api/projects/{pid}")
    def delete(pid: str):
        out = folder(pid)
        with lock:
            if busy(pid):
                raise HTTPException(409, "Wait for this project to finish first.")
            shutil.rmtree(out)
            jobs.pop(pid, None)
        return {"deleted": pid}

    @app.get("/api/projects/{pid}/video")
    def video(pid: str, download: bool = False):
        out = folder(pid)
        if not (out / "video.mp4").exists():
            raise HTTPException(404, "No video yet.")
        stem = Path(describe(pid)["name"]).stem
        return FileResponse(out / "video.mp4", media_type="video/mp4",
                            filename=f"{stem}-edited.mp4" if download else None)

    @app.get("/api/projects/{pid}/source")
    def source(pid: str):
        found = next((f for f in folder(pid).glob("source.*") if f.suffix in VIDEO_TYPES), None)
        if not found:
            raise HTTPException(404, "Recording not found.")
        return FileResponse(found)

    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app


def serve(home=None, port=8765, open_browser=True):
    import uvicorn

    app = create_app(home)
    url = f"http://127.0.0.1:{port}/"
    print(f"WaziriCut is at {url}  (press Ctrl+C to stop)")
    if open_browser and not os.environ.get("CI"):
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
