"""표(엑셀·관리대장 캡처) 인식: 머리글 칸(성명, 생년월일, 주소 …) 아래의 같은 열 값을 찾는다.

OCR 은 표의 한 행을 여러 '줄'로 쪼개 돌려주기도 하므로, 줄 대신 단어들을 세로 위치로
다시 묶어 '행'을 만든다. 머리글이 있는 행의 모든 단어를 열 기준점으로 삼고,
아래 행의 단어를 가장 가까운 기준점(열)에 배정한다.

라벨이 왼쪽, 값이 오른쪽에 떨어져 있는 폼 화면은 detect_form_values 가 맡는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.detect import keywords as kw_list
from app.detect.normalize import normalize
from app.detect.patterns import PATTERNS
from app.detect.validators import digits_only
from app.ocr.base import Box, OcrLine, OcrResult, OcrWord, union_boxes

# 머리글 글자 → 카테고리. 긴 것부터 검사한다.
HEADER_MAP: list[tuple[str, str]] = sorted([
    ("주민등록번호", "rrn"), ("주민번호", "rrn"), ("외국인등록번호", "rrn"),
    ("성명", "name"), ("이름", "name"), ("성함", "name"), ("고객명", "name"), ("회원명", "name"),
    ("예금주", "name"), ("수령인", "name"), ("받는분", "name"), ("보내는분", "name"), ("주문자", "name"),
    ("신청자", "name"), ("신청인", "name"), ("보호자", "name"), ("담당자", "name"), ("학생명", "name"),
    ("생년월일", "birth"), ("생일", "birth"), ("출생일", "birth"),
    ("휴대전화", "phone"), ("휴대폰", "phone"), ("핸드폰", "phone"), ("전화번호", "phone"), ("연락처", "phone"),
    ("전화", "phone"), ("휴대폰번호", "phone"),
    ("이메일", "email"), ("메일", "email"), ("e-mail", "email"), ("email", "email"),
    ("주소", "address"), ("거주지", "address"), ("배송지", "address"), ("주소지", "address"),
    ("계좌번호", "account"), ("계좌", "account"),
    ("운송장번호", "tracking"), ("송장번호", "tracking"), ("운송장", "tracking"), ("등기번호", "tracking"),
    ("회원번호", "id_number"), ("고객번호", "id_number"), ("사번", "id_number"), ("학번", "id_number"),
    ("아이디", "id_number"), ("회원id", "id_number"), ("id", "id_number"),
], key=lambda kv: -len(kv[0]))

_REGION = PATTERNS["address_region"][0]
_STRIP = re.compile(r"[\s()\[\]（）:：*·]")


def header_category(text: str) -> str | None:
    t = _STRIP.sub("", text).lower()
    if not t:
        return None
    for kw, cat in HEADER_MAP:
        if t.startswith(kw) and len(t) <= len(kw) + 5:
            return cat
    return None


@dataclass
class Row:
    words: list[OcrWord]

    @property
    def cy(self) -> float:
        return sum(w.box[1] + w.box[3] / 2 for w in self.words) / len(self.words)

    @property
    def h(self) -> float:
        return max(1.0, sorted(w.box[3] for w in self.words)[len(self.words) // 2])


def group_rows(ocr: OcrResult) -> list[Row]:
    words = [w for ln in ocr.lines for w in ln.words]
    words.sort(key=lambda w: w.box[1] + w.box[3] / 2)
    rows: list[Row] = []
    for w in words:
        cy = w.box[1] + w.box[3] / 2
        if rows and abs(cy - rows[-1].cy) <= rows[-1].h * 0.5:
            rows[-1].words.append(w)
        else:
            rows.append(Row([w]))
    for r in rows:
        r.words.sort(key=lambda w: w.box[0])
    return rows


def _validate(cat: str, text: str) -> str | None:
    """칸 값이 그 카테고리답게 생겼는지 확인하고, 최종 카테고리를 돌려준다."""
    compact = re.sub(r"\s", "", text)
    d = digits_only(compact)
    hangul = len(re.findall(r"[가-힣]", compact))
    if cat == "name":
        return "name" if 2 <= hangul <= 5 and len(d) == 0 and len(compact) <= 6 else None
    if cat == "birth":
        return "birth" if 6 <= len(d) <= 8 else None
    if cat == "phone":
        if 9 <= len(d) <= 12:
            return "phone_mobile" if d.startswith("01") else "phone_landline"
        return None
    if cat == "email":
        return "email" if "@" in compact else None
    if cat == "address":
        return "address" if hangul >= 3 else None
    if cat == "account":
        return "account" if 10 <= len(d) <= 16 else None
    if cat == "rrn":
        return "rrn" if len(d) >= 6 else None
    if cat == "tracking":
        return "tracking" if 10 <= len(d) <= 14 else None
    if cat == "id_number":
        return "id_number" if len(compact) >= 3 and re.search(r"[A-Za-z0-9]", compact) else None
    return None


def merge_close(words: list[OcrWord], h: float) -> list[OcrWord]:
    """글자 사이 간격이 좁은 단어를 하나로 합친다 ("회 원 번호" → "회원번호")."""
    out: list[OcrWord] = []
    for w in words:
        if out:
            prev = out[-1]
            gap = w.box[0] - (prev.box[0] + prev.box[2])
            if gap <= h * 0.35:
                out[-1] = OcrWord(prev.text + w.text, union_boxes([prev.box, w.box]))
                continue
        out.append(w)
    return out


def _has_data(tokens: list[OcrWord]) -> bool:
    """값이 섞인 행("주소 서울특별시 …", "생년월일 1990.01.01")은 표 머리글이 아니다."""
    text = "".join(w.text for w in tokens)
    return "@" in text or len(digits_only(text)) >= 6 or bool(_REGION.search(text))


# ---------- 폼 화면 (왼쪽 라벨 → 오른쪽 값) ----------

_FULL_DATE = re.compile(r"(?:19|20)\d{2}[.\-/년](\d{1,2})[.\-/월](\d{1,2})[일.]?")
# 한글 라벨을 잘못 읽었을 때 나오는 글자: 한자, 낱자모, 낫표, 느낌표 등
_GARBLED = re.compile(r"[\u3130-\u318f\u4e00-\u9fff「」『』!|]")


def _is_full_date(text: str) -> bool:
    m = _FULL_DATE.fullmatch(re.sub(r"\s", "", normalize(text)))
    return bool(m) and 1 <= int(m.group(1)) <= 12 and 1 <= int(m.group(2)) <= 31


def _is_garbled_label(text: str) -> bool:
    compact = re.sub(r"\s", "", text)
    return len(compact) <= 10 and not digits_only(compact) and bool(_GARBLED.search(compact))


def _left_neighbor(lines: list[OcrLine], value: OcrLine) -> OcrLine | None:
    """같은 높이에서 바로 왼쪽에 있는 칸."""
    x, y, _, h = value.box
    best, best_right = None, -1
    for ln in lines:
        bx, by, bw, bh = ln.box
        if ln is value or bx + bw > x or abs((by + bh / 2) - (y + h / 2)) > 0.5 * max(h, bh):
            continue
        if bx + bw > best_right:
            best, best_right = ln, bx + bw
    return best


def _form_value(cat: str, text: str) -> str | None:
    compact = re.sub(r"\s", "", text)
    if cat == "name":
        if compact in kw_list.NOT_NAME_VALUES or re.search(r"[0-9A-Za-z]", compact):
            return None
        if re.fullmatch(r"[가-힣]+", compact):
            return "name" if 2 <= len(compact) <= 4 and kw_list.has_surname(compact) else None
        # 이름 일부가 한자로 잘못 읽힌 경우
        return "name" if len(compact) <= 5 and re.fullmatch(r"[가-힣\u4e00-\u9fff]{2,}", compact) else None
    # 옆 칸이 또 다른 머리글("주소 | 가입일자")인 경우를 막기 위해 숫자가 있어야 값으로 본다
    if cat in ("address", "id_number") and not digits_only(compact):
        return None
    return _validate(cat, normalize(text))


def detect_form_values(lines: list[OcrLine]) -> list[tuple[str, str, Box]]:
    """(카테고리, 값 글자, 박스) 목록. lines 는 칸 단위로 나뉜 줄이어야 한다."""
    out: list[tuple[str, str, Box]] = []
    for value in lines:
        if not value.words or header_category(value.text):
            continue
        label = _left_neighbor(lines, value)
        if label is None:
            continue
        cat = header_category(label.text)
        if cat:
            final = _form_value(cat, value.text)
        else:
            # "생년월일"은 OCR 이 자주 잘못 읽는다. 읽을 수 없는 라벨 옆의 날짜는 생년월일로 본다.
            final = "birth" if _is_garbled_label(label.text) and _is_full_date(value.text) else None
        if final:
            out.append((final, value.text, value.box))
    return out


# ---------- 표 ----------

def detect_table_cells(ocr: OcrResult) -> list[tuple[str, str, Box]]:
    """(카테고리, 칸 글자, 박스) 목록."""
    rows = group_rows(ocr)
    out: list[tuple[str, str, Box]] = []
    anchors: list[tuple[float, str | None]] | None = None
    for row in rows:
        tokens = merge_close(row.words, row.h)
        cats = [header_category(w.text) for w in tokens]
        pii_headers = sum(1 for c in cats if c)
        if pii_headers >= 1 and len(tokens) >= 3:
            # 머리글 행으로 판단: 이 행의 모든 단어가 열 기준점
            # 머리글 행은 대부분 머리글처럼 짧은 단어로 이루어진다
            short = sum(1 for w in tokens if len(w.text) <= 8)
            if short >= len(tokens) * 0.7 and not _has_data(tokens):
                anchors = [(w.box[0] + w.box[2] / 2, c) for w, c in zip(tokens, cats)]
                continue
        if not anchors:
            continue
        cells: dict[int, list[OcrWord]] = {}
        for w in row.words:
            cx = w.box[0] + w.box[2] / 2
            idx = min(range(len(anchors)), key=lambda i: abs(anchors[i][0] - cx))
            cells.setdefault(idx, []).append(w)
        for idx, ws in cells.items():
            cat = anchors[idx][1]
            if not cat:
                continue
            text = " ".join(w.text for w in ws)
            if header_category(text):
                continue  # 머리글 글자 자체는 가리지 않음
            final = _validate(cat, text)
            if final:
                out.append((final, text, union_boxes([w.box for w in ws])))
    return out
