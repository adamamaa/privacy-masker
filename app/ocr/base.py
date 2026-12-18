from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from PIL import Image

Box = tuple[int, int, int, int]  # (x, y, w, h), 원본 이미지 픽셀 좌표, 정수


def union_boxes(boxes: list[Box]) -> Box:
    x0 = min(b[0] for b in boxes)
    y0 = min(b[1] for b in boxes)
    x1 = max(b[0] + b[2] for b in boxes)
    y1 = max(b[1] + b[3] for b in boxes)
    return (x0, y0, x1 - x0, y1 - y0)


def iou(a: Box, b: Box) -> float:
    ax1, ay1 = a[0] + a[2], a[1] + a[3]
    bx1, by1 = b[0] + b[2], b[1] + b[3]
    iw = max(0, min(ax1, bx1) - max(a[0], b[0]))
    ih = max(0, min(ay1, by1) - max(a[1], b[1]))
    inter = iw * ih
    if inter == 0:
        return 0.0
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union else 0.0


@dataclass
class OcrWord:
    text: str
    box: Box


@dataclass
class OcrLine:
    words: list[OcrWord] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def box(self) -> Box:
        return union_boxes([w.box for w in self.words])


@dataclass
class OcrResult:
    width: int
    height: int
    lines: list[OcrLine] = field(default_factory=list)


class OcrNotAvailable(Exception):
    """한국어 OCR을 쓸 수 없을 때. 메시지에 해결 방법을 한국어로 넣는다."""


class OcrEngine(Protocol):
    name: str

    def recognize(self, image: Image.Image) -> OcrResult: ...
