"""표(엑셀·관리대장 캡처) 인식: 머리글 칸(성명, 생년월일, 주소 …) 아래의 같은 열 값을 찾는다.

OCR 은 표의 한 행을 여러 '줄'로 쪼개 돌려주기도 하므로, 줄 대신 단어들을 세로 위치로
다시 묶어 '행'을 만든다. 머리글이 있는 행의 모든 단어를 열 기준점으로 삼고,
아래 행의 단어를 가장 가까운 기준점(열)에 배정한다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.detect.validators import digits_only
from app.ocr.base import Box, OcrResult, OcrWord, union_boxes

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
    ("회원번호", "id_number"), ("고객번호", "id_number"), ("사번", "id_number"), ("학번", "id_number"),
    ("아이디", "id_number"), ("회원id", "id_number"), ("id", "id_number"),
], key=lambda kv: -len(kv[0]))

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
            if short >= len(tokens) * 0.7:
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
