from app.detect.detector import detect
from app.ocr.base import OcrLine, OcrResult, OcrWord


def cell_ocr(rows: list[list[tuple[int, str]]], row_h: int = 20, gap: int = 10) -> OcrResult:
    """표처럼 칸마다 따로 떨어진 OCR 결과 (각 칸이 별도의 '줄')."""
    lines = []
    y = 10
    for row in rows:
        for x, text in row:
            words, cx = [], x
            for tok in text.split(" "):
                w = len(tok) * 10
                words.append(OcrWord(tok, (cx, y, w, row_h)))
                cx += w + 10
            lines.append(OcrLine(words))
        y += row_h + gap
    return OcrResult(1200, y, lines)


HEADER = [(10, "연번"), (80, "회원번호"), (200, "성명"), (280, "생년월일"), (380, "성별"),
          (440, "휴대전화"), (580, "이메일"), (760, "주소 (거주지)"), (1000, "가입일자")]


def row(n, mid, name, birth, sex, phone, email, addr, joined):
    return [(10, n), (70, mid), (195, name), (275, birth), (385, sex),
            (430, phone), (560, email), (720, addr), (995, joined)]


def test_table_columns():
    ocr = cell_ocr([HEADER,
                    row("1", "M2024-001", "홍길동", "1988.04.12", "남", "010-0000-0000",
                        "gildong@example.com", "서울특별시 강남구 테헤란로 123", "2024-01-05"),
                    row("2", "M2024-002", "김철수", "1992.11.23", "남", "010-0000-0000",
                        "chulsoo@example.com", "부산광역시 해운대구 해운대로 456", "2024-01-08")])
    found = detect(ocr)
    cats = [f.category for f in found]
    assert cats.count("name") == 2
    assert cats.count("birth") == 2
    assert cats.count("id_number") == 2
    assert cats.count("phone_mobile") == 2
    assert cats.count("address") == 2
    # 머리글 자체, 성별, 가입일은 가리지 않음
    assert not [f for f in found if f.box[1] < 30]
    assert all(f.preview[0] != "2" or f.category != "birth" for f in found)


def test_split_phone_digits():
    from tests.helpers import make_ocr
    found = detect(make_ocr(["010-000 0-0000"]))
    assert any(f.category == "phone_mobile" for f in found)


def test_email_with_spaced_dot():
    from tests.helpers import make_ocr
    found = detect(make_ocr(["jimin@example. com"]))
    assert any(f.category == "email" for f in found)
