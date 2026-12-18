"""OCR 오인식 보정. 글자 1개를 글자 1개로만 바꿔 길이를 유지한다."""

DASHES = set("‐‑‒–—―−～~ㅡ")
FULLWIDTH_DIGITS = {chr(0xFF10 + i): str(i) for i in range(10)}
ZERO_LIKE = set("Ooㅇ")
ONE_LIKE = set("lI|")


def _is_digit(ch: str) -> bool:
    return ch.isascii() and ch.isdigit() or ch in FULLWIDTH_DIGITS


def _pass(src: str) -> str:
    out = []
    n = len(src)
    for i, ch in enumerate(src):
        if ch in DASHES:
            out.append("-")
        elif ch in FULLWIDTH_DIGITS:
            out.append(FULLWIDTH_DIGITS[ch])
        elif ch == "：":
            out.append(":")
        elif ch in ZERO_LIKE or ch in ONE_LIKE:
            prev_d = i > 0 and _is_digit(src[i - 1])
            next_d = i + 1 < n and _is_digit(src[i + 1])
            if prev_d or next_d:
                out.append("0" if ch in ZERO_LIKE else "1")
            else:
                out.append(ch)
        else:
            out.append(ch)
    return "".join(out)


def normalize(src: str) -> str:
    # 두 번 돌려 "Ol0" 처럼 오인식 글자가 연달아 있는 경우도 고친다
    result = _pass(_pass(src))
    assert len(result) == len(src)
    return result
