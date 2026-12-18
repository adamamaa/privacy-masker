from __future__ import annotations

import io
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app import pipeline, session_store, settings_store
from app.config import ALLOWED_EXT, MAX_FILE_BYTES, MAX_FILES_PER_UPLOAD, STATIC_DIR
from app.detect.categories import CATEGORIES
from app.detect.detector import detect, find_same_text
from app.masker import render, to_png_bytes
from app.ocr.base import OcrNotAvailable
from app.schemas import ExportRequest, RenderRequest, SameTextRequest, Settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    session_store.clear()
    yield
    session_store.clear()


app = FastAPI(title="캡처 개인정보 가리기", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code, "message": message})


def not_found() -> JSONResponse:
    return err(404, "not_found", "이미지를 찾을 수 없습니다. 다시 불러와 주세요.")


def masked_name(name: str, used: set[str]) -> str:
    stem = Path(name).stem or "image"
    candidate = f"{stem}_masked.png"
    n = 2
    while candidate in used:
        candidate = f"{stem}_masked_{n}.png"
        n += 1
    used.add(candidate)
    return candidate


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health():
    ready, message = await run_in_threadpool(pipeline.ocr_status)
    return {"ok": True, "ocr": "windows", "ocr_ready": ready, "message": message}


@app.get("/api/categories")
def categories():
    return CATEGORIES


@app.post("/api/images")
async def upload(files: list[UploadFile] = File(...)):
    images, rejected = [], []
    for i, f in enumerate(files):
        name = f.filename or f"붙여넣기_{datetime.now():%H%M%S}.png"
        if i >= MAX_FILES_PER_UPLOAD:
            rejected.append({"name": name, "reason": f"한 번에 {MAX_FILES_PER_UPLOAD}장까지만 넣을 수 있습니다."})
            continue
        ext = Path(name).suffix.lower()
        if ext and ext not in ALLOWED_EXT:
            rejected.append({"name": name, "reason": "PNG, JPG, WEBP, BMP 이미지만 넣을 수 있습니다."})
            continue
        data = await f.read()
        if len(data) > MAX_FILE_BYTES:
            rejected.append({"name": name, "reason": "20MB보다 큰 파일은 넣을 수 없습니다."})
            continue
        try:
            entry = await run_in_threadpool(session_store.add, name, data)
        except Exception:
            rejected.append({"name": name, "reason": "이미지 파일을 열 수 없습니다."})
            continue
        images.append({"image_id": entry.image_id, "name": entry.name,
                       "width": entry.width, "height": entry.height})
    return {"images": images, "rejected": rejected}


@app.get("/api/images/{image_id}/original")
def original(image_id: str):
    entry = session_store.get(image_id)
    if not entry:
        return not_found()
    return FileResponse(entry.path, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.post("/api/images/{image_id}/detect")
async def detect_image(image_id: str):
    entry = session_store.get(image_id)
    if not entry:
        return not_found()
    try:
        img = await run_in_threadpool(session_store.open_image, entry)
        ocr, findings, ms = await run_in_threadpool(pipeline.analyze, img, settings_store.load())
    except OcrNotAvailable as e:
        return err(503, "ocr_unavailable", str(e))
    except Exception as e:  # noqa: BLE001
        return err(500, "ocr_failed", f"글자를 읽는 중 오류가 났습니다: {type(e).__name__}")
    entry.ocr = ocr
    word_count = sum(len(ln.words) for ln in ocr.lines)
    return {"image_id": image_id, "findings": [f.model_dump() for f in findings],
            "ocr_ms": ms, "word_count": word_count}


@app.post("/api/redetect")
async def redetect_all():
    """설정을 바꾼 뒤 OCR 은 다시 하지 않고 탐지만 다시 한다."""
    settings = settings_store.load()
    out = {}
    for entry in session_store.all_entries():
        if entry.ocr is not None:
            out[entry.image_id] = [f.model_dump() for f in detect(entry.ocr, settings)]
    return {"findings": out}


@app.post("/api/images/{image_id}/render")
async def render_image(image_id: str, req: RenderRequest):
    entry = session_store.get(image_id)
    if not entry:
        return not_found()

    def job() -> bytes:
        return to_png_bytes(render(session_store.open_image(entry), req.boxes, req.style))

    data = await run_in_threadpool(job)
    return Response(content=data, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.post("/api/same-text")
def same_text(req: SameTextRequest):
    matches = {}
    for entry in session_store.all_entries():
        if entry.ocr is None:
            continue
        boxes = find_same_text(entry.ocr, req.text)
        if boxes:
            matches[entry.image_id] = [list(b) for b in boxes]
    return {"matches": matches}


@app.post("/api/export")
async def export(req: ExportRequest):
    def job() -> bytes:
        buf = io.BytesIO()
        used: set[str] = set()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for item in req.items:
                entry = session_store.get(item.image_id)
                if not entry:
                    continue
                png = to_png_bytes(render(session_store.open_image(entry), item.boxes, req.style))
                z.writestr(masked_name(entry.name, used), png)
        return buf.getvalue()

    data = await run_in_threadpool(job)
    fname = f"masked_{datetime.now():%Y%m%d_%H%M%S}.zip"
    return Response(content=data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@app.delete("/api/session")
def clear_session():
    session_store.clear()
    return {"ok": True}


@app.get("/api/settings")
def get_settings():
    return settings_store.load()


@app.put("/api/settings")
def put_settings(s: Settings):
    return settings_store.save(s)
