"""테스트용 가짜 캡처 이미지 4장을 tests/samples/ 에 만든다. 모든 값은 가짜다.

실행: python scripts\\make_samples.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "samples"

FONT_CANDIDATES = [
    "C:/Windows/Fonts/malgun.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
]


def font(size: int) -> ImageFont.FreeTypeFont:
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    sys.exit("한글 글꼴을 찾지 못했습니다 (맑은 고딕 필요).")


def chat() -> tuple[Image.Image, list[str]]:
    img = Image.new("RGB", (1080, 1400), "#B2C7D9")
    d = ImageDraw.Draw(img)
    f, fs = font(40), font(30)
    bubbles = [
        (False, "홍길동", "내일 몇 시에 볼까?"),
        (True, None, "3시 어때? 내 번호 010-0000-0000"),
        (False, "홍길동", "좋아. 회비는 여기로 보내줘"),
        (False, "홍길동", "국민은행 123456-01-654321"),
        (True, None, "예금주: 김철수 맞지?"),
        (False, "홍길동", "응 맞아 고마워"),
    ]
    y = 60
    for me, name, text in bubbles:
        tw = d.textlength(text, font=f)
        if me:
            x = 1080 - 60 - tw - 40
            d.rounded_rectangle([x, y, x + tw + 40, y + 80], 20, fill="#FEE500")
            d.text((x + 20, y + 18), text, fill="black", font=f)
            y += 120
        else:
            d.text((140, y), name, fill="#333333", font=fs)
            d.ellipse([40, y, 120, y + 80], fill="#9BB0C4")
            d.rounded_rectangle([140, y + 45, 140 + tw + 40, y + 125], 20, fill="white")
            d.text((160, y + 63), text, fill="black", font=f)
            y += 170
    return img, ["phone_mobile", "account", "name"]


def delivery() -> tuple[Image.Image, list[str]]:
    img = Image.new("RGB", (1080, 1200), "white")
    d = ImageDraw.Draw(img)
    f, fb = font(40), font(52)
    d.text((60, 60), "배송 조회", fill="black", font=fb)
    rows = [
        "택배사  CJ대한통운",
        "운송장번호  0000 0000 0000",
        "수령인: 이몽룡",
        "연락처  010-0000-0000",
        "주소  서울특별시 마포구 월드컵북로 396",
        "상세주소  101동 1203호",
        "결제금액  25,000원",
    ]
    y = 200
    for r in rows:
        d.text((60, y), r, fill="#222222", font=f)
        d.line([60, y + 80, 1020, y + 80], fill="#EEEEEE", width=2)
        y += 120
    return img, ["tracking", "name", "phone_mobile", "address"]


def member() -> tuple[Image.Image, list[str]]:
    img = Image.new("RGB", (1920, 1080), "#F5F6F8")
    d = ImageDraw.Draw(img)
    f, fb = font(36), font(48)
    d.text((120, 80), "회원정보 수정", fill="black", font=fb)
    rows = [
        ("이름", "성춘향"),
        ("이메일", "chunhyang.sung@example.com"),
        ("생년월일", "1995.05.05"),
        ("주민등록번호", "950505-2******"),
        ("휴대전화", "010-0000-0000"),
        ("카드", "4111-1111-1111-1111"),
    ]
    y = 220
    for k, v in rows:
        d.text((160, y), k, fill="#555555", font=f)
        d.rounded_rectangle([560, y - 15, 1500, y + 60], 10, fill="white", outline="#DDDDDD")
        d.text((590, y), v, fill="black", font=f)
        y += 120
    return img, ["name", "email", "birth", "rrn", "phone_mobile", "card"]


def long_scroll() -> tuple[Image.Image, list[str]]:
    img = Image.new("RGB", (1080, 4000), "white")
    d = ImageDraw.Draw(img)
    f = font(38)
    filler = "오늘 회의 내용을 정리해서 공유드립니다."
    y = 80
    for i in range(30):
        d.text((60, y), f"{i + 1}. {filler}", fill="#333333", font=f)
        y += 120
    d.text((60, y), "담당자 연락처 010-0000-0000", fill="black", font=f)
    y += 120
    d.text((60, y), "문의 메일 manager.kim@example.com", fill="black", font=f)
    return img, ["phone_mobile", "email"]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in [("chat", chat), ("delivery", delivery), ("member", member), ("long", long_scroll)]:
        img, expected = fn()
        img.save(OUT / f"{name}.png")
        (OUT / f"{name}.expected.json").write_text(
            json.dumps({"categories": expected}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"만듦: tests/samples/{name}.png  (기대 카테고리: {', '.join(expected)})")


if __name__ == "__main__":
    main()
