"""이미지 1장: OCR → 탐지. OCR 은 전용 스레드 1개에서만 실행한다."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

from app.detect.detector import detect
from app.ocr.base import OcrEngine, OcrNotAvailable, OcrResult
from app.schemas import Finding, Settings

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ocr")
_engine: OcrEngine | None = None
_engine_error: str | None = None


def set_engine(engine: OcrEngine | None) -> None:
    """테스트용: 가짜 엔진을 끼운다."""
    global _engine, _engine_error
    _engine, _engine_error = engine, None


def _get_engine() -> OcrEngine:
    global _engine, _engine_error
    if _engine is None:
        from app.ocr.windows_ocr import WindowsOcrEngine
        try:
            _engine = WindowsOcrEngine()
            _engine_error = None
        except OcrNotAvailable as e:
            _engine_error = str(e)
            raise
    return _engine


def ocr_status() -> tuple[bool, str]:
    try:
        _executor.submit(_get_engine).result()
        return True, "OCR 준비됨"
    except OcrNotAvailable as e:
        return False, str(e)
    except Exception as e:  # noqa: BLE001
        return False, f"OCR 을 시작하지 못했습니다: {e}"


def run_ocr(image: Image.Image) -> tuple[OcrResult, int]:
    def job():
        eng = _get_engine()
        t = time.perf_counter()
        res = eng.recognize(image)
        return res, int((time.perf_counter() - t) * 1000)
    return _executor.submit(job).result()


def analyze(image: Image.Image, settings: Settings | None) -> tuple[OcrResult, list[Finding], int]:
    ocr, ms = run_ocr(image)
    return ocr, detect(ocr, settings), ms
