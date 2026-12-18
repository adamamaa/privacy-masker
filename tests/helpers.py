from app.ocr.base import OcrLine, OcrResult, OcrWord


def make_ocr(lines: list[str], char_w: int = 10, line_h: int = 20, gap: int = 10) -> OcrResult:
    """문자열 줄 목록으로 가짜 OCR 결과를 만든다. 단어는 공백으로 나눈다."""
    out = []
    y = 10
    for text in lines:
        x = 10
        words = []
        for token in text.split(" "):
            if not token:
                x += char_w
                continue
            w = len(token) * char_w
            words.append(OcrWord(text=token, box=(x, y, w, line_h)))
            x += w + char_w
        out.append(OcrLine(words=words))
        y += line_h + gap
    return OcrResult(width=1000, height=y + 10, lines=out)
