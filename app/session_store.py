"""업로드 이미지를 tmp/ 에, OCR 결과는 메모리에만 보관한다."""
from __future__ import annotations

import io
import shutil
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

from app.config import TMP_DIR
from app.ocr.base import OcrResult
from app.ocr.windows_ocr import to_rgb


@dataclass
class ImageEntry:
    image_id: str
    name: str
    path: Path
    width: int
    height: int
    ocr: OcrResult | None = None   # 디스크에 저장하지 않음


_lock = threading.Lock()
_images: dict[str, ImageEntry] = {}
_session_dir = TMP_DIR / "session"


def clear() -> None:
    with _lock:
        _images.clear()
        if TMP_DIR.exists():
            for p in TMP_DIR.iterdir():
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    try:
                        p.unlink()
                    except OSError:
                        pass


def add(name: str, data: bytes) -> ImageEntry:
    img = Image.open(io.BytesIO(data))
    img.load()
    img = to_rgb(ImageOps.exif_transpose(img))
    image_id = uuid.uuid4().hex[:12]
    _session_dir.mkdir(parents=True, exist_ok=True)
    path = _session_dir / f"{image_id}.png"
    img.save(path, "PNG")
    entry = ImageEntry(image_id, name, path, img.width, img.height)
    with _lock:
        _images[image_id] = entry
    return entry


def get(image_id: str) -> ImageEntry | None:
    with _lock:
        return _images.get(image_id)


def all_entries() -> list[ImageEntry]:
    with _lock:
        return list(_images.values())


def open_image(entry: ImageEntry) -> Image.Image:
    img = Image.open(entry.path)
    img.load()
    return img.convert("RGB")
