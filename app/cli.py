"""화면 없이 테스트: python -m app.cli <입력이미지> -o <출력.png> [--style solid|pixelate|blur]"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageOps

from app import settings_store
from app.masker import render, to_png_bytes
from app.pipeline import analyze


def main() -> None:
    ap = argparse.ArgumentParser(description="캡처 이미지 개인정보 자동 가림")
    ap.add_argument("input")
    ap.add_argument("-o", "--output", default=None)
    ap.add_argument("--style", default="solid", choices=["solid", "pixelate", "blur"])
    args = ap.parse_args()

    img = ImageOps.exif_transpose(Image.open(args.input)).convert("RGB")
    ocr, findings, ms = analyze(img, settings_store.load())
    print(f"OCR {ms}ms, {len(ocr.lines)}줄, 탐지 {len(findings)}개")
    for f in findings:
        mark = "■" if f.checked else "□"
        print(f"  {mark} [{f.confidence:6}] {f.label:10} {f.preview}")
    out = Path(args.output or Path(args.input).with_name(Path(args.input).stem + "_masked.png"))
    boxes = [f.box for f in findings if f.checked]
    out.write_bytes(to_png_bytes(render(img, boxes, args.style)))
    print(f"저장: {out}")


if __name__ == "__main__":
    main()
