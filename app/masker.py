from __future__ import annotations

import io
from typing import Literal

from PIL import Image, ImageDraw, ImageFilter

from app.config import MASK_PADDING_PX

Style = Literal["solid", "pixelate", "blur"]


def _clip(box: list[int], pad: int, w: int, h: int) -> tuple[int, int, int, int] | None:
    x, y, bw, bh = (int(v) for v in box[:4])
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(w, x + bw + pad), min(h, y + bh + pad)
    if x1 <= x0 or y1 <= y0:
        return None
    return x0, y0, x1, y1


def render(image: Image.Image, boxes: list[list[int]], style: Style = "solid",
           padding: int = MASK_PADDING_PX) -> Image.Image:
    """원본은 건드리지 않고 복사본에 가림을 적용해 돌려준다."""
    out = image.convert("RGB").copy()
    w, h = out.size
    draw = ImageDraw.Draw(out)
    for box in boxes:
        r = _clip(box, padding, w, h)
        if r is None:
            continue
        x0, y0, x1, y1 = r
        rw, rh = x1 - x0, y1 - y0
        if style == "solid":
            draw.rectangle([x0, y0, x1 - 1, y1 - 1], fill=(0, 0, 0))
        elif style == "pixelate":
            b = max(10, rh // 2)
            region = out.crop(r)
            small = region.resize((max(1, rw // b), max(1, rh // b)), Image.BOX)
            out.paste(small.resize((rw, rh), Image.NEAREST), (x0, y0))
        else:  # blur
            region = out.crop(r)
            radius = max(8, rh // 2)
            region = region.filter(ImageFilter.GaussianBlur(radius)).filter(ImageFilter.GaussianBlur(radius))
            out.paste(region, (x0, y0))
    return out


def to_png_bytes(image: Image.Image) -> bytes:
    """메타데이터 없이 PNG 로 저장 (exif·pnginfo 인자를 넘기지 않는다)."""
    buf = io.BytesIO()
    clean = Image.new(image.mode, image.size)
    clean.paste(image)
    clean.save(buf, "PNG")
    return buf.getvalue()
