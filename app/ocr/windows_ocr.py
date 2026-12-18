"""Windows 내장 OCR(Windows.Media.Ocr)을 쓰는 OCR 엔진.

- 모델 다운로드 없이 기기 안에서만 동작한다.
- 이 파일의 winrt import 는 Windows 에서만 성공한다. 다른 OS 에서는
  WindowsOcrEngine() 생성 시 OcrNotAvailable 이 난다.

직접 실행해서 테스트:  python -m app.ocr.windows_ocr <이미지경로>
"""
from __future__ import annotations

import asyncio
import sys
import time
import uuid
from pathlib import Path
from typing import Callable

from PIL import Image

from app.config import TILE_OVERLAP_PX, TMP_DIR, UPSCALE_IF_WIDTH_BELOW
from app.ocr.base import OcrLine, OcrNotAvailable, OcrResult, OcrWord, iou

RawWord = tuple[str, float, float, float, float]  # text, x, y, w, h (타일 좌표)
RawLine = list[RawWord]

INSTALL_HELP = (
    "Windows 한국어 OCR 을 사용할 수 없습니다. PowerShell 을 '관리자 권한'으로 열고 "
    'Add-WindowsCapability -Online -Name "Language.OCR~~~ko-KR~0.0.1.0" 을 실행한 뒤 '
    "프로그램을 다시 시작하세요. (README.md 의 '한국어 OCR 설치' 참고)"
)


def to_rgb(image: Image.Image) -> Image.Image:
    """투명 배경은 흰색 위에 합성하고 RGB 로 바꾼다."""
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[-1])
        return bg
    return image.convert("RGB")


def run_tiled(image: Image.Image, max_dim: int, ocr_tile: Callable[[Image.Image], list[RawLine]],
              upscale_below: int = UPSCALE_IF_WIDTH_BELOW, overlap: int = TILE_OVERLAP_PX) -> OcrResult:
    """확대·분할·좌표 복원·중복 제거를 처리한다. ocr_tile 은 타일 이미지 → 줄 목록."""
    src = to_rgb(image)
    orig_w, orig_h = src.size

    scale = 1.0
    if orig_w < upscale_below:
        scale = 2.0
    if orig_w * scale > max_dim:
        scale = max_dim / orig_w
    work = src
    if scale != 1.0:
        work = src.resize((max(1, round(orig_w * scale)), max(1, round(orig_h * scale))), Image.LANCZOS)
    ww, wh = work.size

    tile_h = max_dim
    step = max(1, tile_h - overlap)
    offsets = [0] if wh <= tile_h else list(range(0, max(1, wh - overlap), step))

    lines: list[OcrLine] = []
    for y_off in offsets:
        tile = work.crop((0, y_off, ww, min(wh, y_off + tile_h)))
        for raw_line in ocr_tile(tile):
            words = []
            for text, x, y, w, h in raw_line:
                if not text:
                    continue
                bx = int(round(x / scale))
                by = int(round((y + y_off) / scale))
                bw = max(1, int(round(w / scale)))
                bh = max(1, int(round(h / scale)))
                words.append(OcrWord(text=text, box=(bx, by, bw, bh)))
            if words:
                lines.append(OcrLine(words=words))

    # 겹침 구간에서 두 번 읽힌 줄 제거
    unique: list[OcrLine] = []
    for line in lines:
        dup = any(u.text == line.text and iou(u.box, line.box) >= 0.5 for u in unique)
        if not dup:
            unique.append(line)
    unique.sort(key=lambda ln: (ln.box[1], ln.box[0]))
    return OcrResult(width=orig_w, height=orig_h, lines=unique)


def _init_apartment() -> None:
    """스레드에서 Windows 런타임을 쓸 수 있게 초기화 (버전에 따라 없을 수 있음)."""
    for mod_name in ("winrt.runtime", "winrt"):
        try:
            mod = __import__(mod_name, fromlist=["init_apartment"])
            fn = getattr(mod, "init_apartment", None)
            if fn is not None:
                try:
                    fn()
                except Exception:
                    pass  # 이미 초기화된 경우 등
                return
        except Exception:
            continue


class WindowsOcrEngine:
    name = "windows"

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OcrNotAvailable("Windows OCR 은 Windows 에서만 동작합니다.")
        _init_apartment()
        try:
            from winrt.windows.globalization import Language
            from winrt.windows.media.ocr import OcrEngine as WinOcr
        except Exception as e:  # noqa: BLE001
            raise OcrNotAvailable(
                f"winrt 패키지를 불러오지 못했습니다({e}). 가상환경을 켠 뒤 "
                "pip install -r requirements.txt 를 다시 실행하세요."
            ) from e

        engine = None
        for tag in ("ko-KR", "ko"):
            lang = Language(tag)
            if WinOcr.is_language_supported(lang):
                engine = WinOcr.try_create_from_language(lang)
                if engine is not None:
                    break
        if engine is None:
            raise OcrNotAvailable(INSTALL_HELP)
        self._engine = engine
        self.max_dim = int(WinOcr.max_image_dimension)

    async def _ocr_png(self, png_path: str) -> list[RawLine]:
        from winrt.windows.graphics.imaging import BitmapDecoder
        from winrt.windows.storage import FileAccessMode, StorageFile

        file = await StorageFile.get_file_from_path_async(png_path)
        stream = await file.open_async(FileAccessMode.READ)
        try:
            decoder = await BitmapDecoder.create_async(stream)
            bitmap = await decoder.get_software_bitmap_async()
            result = await self._engine.recognize_async(bitmap)
        finally:
            try:
                stream.close()
            except Exception:
                pass
        lines: list[RawLine] = []
        for line in result.lines:
            words: RawLine = []
            for w in line.words:
                r = w.bounding_rect
                words.append((w.text, float(r.x), float(r.y), float(r.width), float(r.height)))
            lines.append(words)
        return lines

    def _ocr_tile(self, tile: Image.Image) -> list[RawLine]:
        TMP_DIR.mkdir(parents=True, exist_ok=True)
        path = (TMP_DIR / f"ocr_{uuid.uuid4().hex}.png").resolve()
        try:
            tile.save(path, "PNG")
            return asyncio.run(self._ocr_png(str(path)))
        finally:
            try:
                path.unlink(missing_ok=True)
            except Exception:
                pass

    def recognize(self, image: Image.Image) -> OcrResult:
        return run_tiled(image, self.max_dim, self._ocr_tile)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("사용법: python -m app.ocr.windows_ocr <이미지경로>")
        sys.exit(1)
    eng = WindowsOcrEngine()
    img = Image.open(sys.argv[1])
    t = time.perf_counter()
    res = eng.recognize(img)
    ms = (time.perf_counter() - t) * 1000
    for ln in res.lines:
        print(f"{ln.box[1]:>5} | {ln.text} | {len(ln.words)}")
    print(f"--- {len(res.lines)}줄, {ms:.0f}ms, max_image_dimension={eng.max_dim}")
