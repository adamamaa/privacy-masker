"""OcrResult → Finding 목록.

탐지한 글자 원문은 반환값의 preview(일부만 보임) 외에는 어디에도 남기지 않는다.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from app.detect import keywords as kw
from app.detect.categories import PRIORITY, label_of
from app.detect.normalize import normalize
from app.detect.patterns import PATTERNS, SEP
from app.detect.table import detect_form_values, detect_table_cells
from app.detect.validators import digits_only, is_date_like, luhn_ok
from app.ocr.base import Box, OcrLine, OcrResult, iou, union_boxes
from app.schemas import Finding, Settings

MONEY_AFTER = set("원₩$%개명건")
MONEY_BEFORE = set("₩$")
NAME_LABEL_COMPACT = re.compile(
    r"(?:이름|성명|성함|예금주|수령인|받는분|보내는분|받는사람|보내는사람|주문자|고객명|신청인|작성자|담당자|보호자)"
    r"[:：]?([가-힣]{2,3})")
ROAD_NOT_AFTER = set("개명분시일원년월층살회번주초%")


@dataclass
class Span:
    category: str
    confidence: str
    start: int
    end: int
    text: str
    source: str = "auto"


# ---------- 미리보기 문자열 ----------

def make_preview(category: str, text: str) -> str:
    text = text.strip()
    if category == "email" and "@" in text:
        user, _, domain = text.replace(" ", "").partition("@")
        return user[:2] + "***@" + domain
    if category == "address":
        return text[:6] + ("…" if len(text) > 6 else "")
    if category == "name":
        return text[:1] + "*" * max(1, len(text) - 1)
    digit_pos = [i for i, c in enumerate(text) if c.isdigit()]
    if len(digit_pos) >= 6:
        keep = set(digit_pos[:3] + digit_pos[-2:])
        return "".join(c if (not c.isdigit() or i in keep) else "*" for i, c in enumerate(text))
    if len(text) <= 2:
        return text[:1] + "*"
    return text[:1] + "*" * (len(text) - 2) + text[-1:]


# ---------- 줄 문자열과 위치 지도 ----------

def build_line(line: OcrLine) -> tuple[str, list[int | None]]:
    parts: list[str] = []
    owner: list[int | None] = []
    for wi, w in enumerate(line.words):
        if wi > 0:
            parts.append(" ")
            owner.append(None)
        parts.append(w.text)
        owner.extend([wi] * len(w.text))
    return "".join(parts), owner


def span_box(line: OcrLine, owner: list[int | None], start: int, end: int) -> Box | None:
    idx = {owner[i] for i in range(start, min(end, len(owner))) if owner[i] is not None}
    if not idx:
        return None
    return union_boxes([line.words[i].box for i in sorted(idx)])


def context_text(lines: list[OcrLine], i: int) -> str:
    """같은 줄 + 가까운 위·아래 줄 (세로 간격이 줄 높이의 2배 이내)."""
    cur = lines[i]
    h = max(1, cur.box[3])
    texts = [cur.text]
    for j in (i - 1, i + 1):
        if 0 <= j < len(lines):
            other = lines[j]
            if j < i:
                gap = cur.box[1] - (other.box[1] + other.box[3])
            else:
                gap = other.box[1] - (cur.box[1] + cur.box[3])
            if gap <= 2 * h:
                texts.append(other.text)
    return " ".join(texts)


def _is_money(norm: str, s: int, e: int) -> bool:
    after = norm[e:e + 1]
    before = norm[s - 1:s] if s > 0 else ""
    return after in MONEY_AFTER or before in MONEY_BEFORE


# ---------- 사용자 사전 ----------

def _dict_pattern(value: str, numeric: bool) -> re.Pattern | None:
    value = value.strip()
    if not value:
        return None
    if numeric:
        d = digits_only(value)
        if len(d) < 4:
            return None
        return re.compile(r"(?<!\d)" + SEP.join(d) + r"(?!\d)")
    chars = [c for c in value if not c.isspace()]
    if not chars:
        return None
    return re.compile(r"\s?".join(re.escape(c) for c in chars), re.IGNORECASE)


def build_dictionary(settings: Settings | None) -> list[tuple[str, re.Pattern]]:
    out: list[tuple[str, re.Pattern]] = []
    if not settings:
        return out
    for item in settings.my_info:
        numeric = item.kind in ("phone", "account", "card")
        p = _dict_pattern(item.value, numeric)
        if p:
            out.append(("my_info", p))
    for word in settings.custom_keywords:
        p = _dict_pattern(word, numeric=False)
        if p:
            out.append(("custom", p))
    return out


# ---------- 한 줄 탐지 ----------

def _iter(key: str, text: str):
    for p in PATTERNS[key]:
        yield from p.finditer(text)


def detect_line_spans(orig: str, norm: str, ctx: str,
                      dictionary: list[tuple[str, re.Pattern]] | None = None) -> list[Span]:
    spans: list[Span] = []

    def add(cat: str, conf: str, s: int, e: int, source: str = "auto") -> None:
        if e > s:
            spans.append(Span(cat, conf, s, e, orig[s:e], source))

    # 사전 (내 정보 / 사용자 키워드): 보정 문자열과 원래 문자열 모두에서 찾는다
    for cat, p in dictionary or []:
        seen = set()
        for text in (norm, orig):
            for m in p.finditer(text):
                if (m.start(), m.end()) not in seen:
                    seen.add((m.start(), m.end()))
                    add(cat, "high", m.start(), m.end(), source=cat)

    # OCR 이 "010-890 1-2345" 처럼 숫자 사이에 공백을 넣는 경우를 위해
    # 숫자·하이픈 사이 공백을 뺀 문자열(tight)에서도 찾는다.
    tidx = [i for i, c in enumerate(norm)
            if not (c == " " and 0 < i < len(norm) - 1
                    and (norm[i - 1].isdigit() or norm[i - 1] in "-*")
                    and (norm[i + 1].isdigit() or norm[i + 1] in "-*"))]
    tight = "".join(norm[i] for i in tidx)

    def numeric(key: str):
        for m in _iter(key, norm):
            yield m.start(), m.end(), m.group(0)
        if len(tight) != len(norm):
            for m in _iter(key, tight):
                yield tidx[m.start()], tidx[m.end() - 1] + 1, m.group(0)

    for s0, e0, _ in numeric("rrn"):
        add("rrn", "high", s0, e0)
    for s0, e0, _ in numeric("phone_mobile"):
        add("phone_mobile", "high", s0, e0)
    for s0, e0, _ in numeric("phone_landline"):
        add("phone_landline", "medium", s0, e0)

    for s0, e0, t in numeric("card"):
        if "*" in t or luhn_ok(t):
            add("card", "high", s0, e0)
        elif kw.any_in(ctx, kw.CARD_KEYWORDS):
            add("card", "medium", s0, e0)

    for s0, e0, _ in numeric("driver"):
        add("driver", "high", s0, e0)
    for m in _iter("passport", orig):
        add("passport", "high" if kw.any_in(ctx, kw.PASSPORT_KEYWORDS) else "medium", m.start(), m.end())

    has_bank = kw.any_in(ctx, kw.BANK_KEYWORDS)
    for s0, e0, t in numeric("account"):
        if 10 <= len(digits_only(t)) <= 16 and not is_date_like(t) and not _is_money(norm, s0, e0):
            add("account", "high" if has_bank else "medium", s0, e0)
    if has_bank:
        for m in _iter("account_bare", norm):
            if not _is_money(norm, m.start(), m.end()):
                add("account", "medium", m.start(), m.end())

    for m in _iter("email", orig):
        add("email", "high", m.start(), m.end())

    if kw.any_in(ctx, kw.COURIER_KEYWORDS):
        for m in _iter("tracking", norm):
            if not _is_money(norm, m.start(), m.end()):
                add("tracking", "medium", m.start(), m.end())

    for m in _iter("car_plate", norm):
        add("car_plate", "medium", m.start(), m.end())

    # 한글 OCR 은 "서 울 특 별 시"처럼 글자 사이에 공백이 끼기도 한다.
    # 공백을 뺀 문자열(compact)에서도 찾고, 위치는 원래 문자열 기준으로 되돌린다.
    cidx = [i for i, c in enumerate(norm) if not c.isspace()]
    compact = "".join(norm[i] for i in cidx)

    def back(cs: int, ce: int) -> tuple[int, int]:
        return cidx[cs], cidx[ce - 1] + 1

    line_end = len(orig.rstrip())
    for m in _iter("address_region", compact):
        s0, _ = back(m.start(), m.end())
        add("address", "medium", s0, line_end)
    for m in _iter("address_road", compact):
        # "택배로 3개" 처럼 조사 + 수량인 경우 제외
        if compact[m.end():m.end() + 1] not in ROAD_NOT_AFTER:
            s0, _ = back(m.start(), m.end())
            add("address", "medium", s0, line_end)
    for m in _iter("address_unit", compact):
        add("address", "medium", *back(m.start(), m.end()))

    if kw.any_in(orig, kw.BIRTH_KEYWORDS) or kw.any_in(compact, kw.BIRTH_KEYWORDS):
        for m in _iter("birth", norm):
            add("birth", "medium", m.start(), m.end())

    label_hits = list(_iter("name_label", norm))
    for m in label_hits:
        name = m.group(1)
        if name not in kw.NAME_LABEL_STOPWORDS:
            add("name", "medium", m.start(1), m.end(1))
    if not label_hits:
        for m in NAME_LABEL_COMPACT.finditer(compact):
            name = m.group(1)
            if name not in kw.NAME_LABEL_STOPWORDS and not any(name.startswith(w) for w in kw.NAME_LABEL_STOPWORDS):
                add("name", "medium", *back(m.start(1), m.end(1)))
    for m in _iter("name_honorific", norm):
        name = m.group(1)
        if kw.has_surname(name) and name not in kw.HONORIFIC_STOPWORDS and name[:-1] not in kw.HONORIFIC_STOPWORDS:
            add("name", "low", m.start(1), m.end(1))

    for m in _iter("ip", norm):
        add("ip", "medium", m.start(), m.end())

    # 같은 줄 안의 겹치는 구간 정리: 우선순위가 높은(또는 같으면 더 긴) 구간을 남긴다
    spans.sort(key=lambda sp: (PRIORITY.get(sp.category, 99), -(sp.end - sp.start)))
    kept: list[Span] = []
    for sp in spans:
        overlap = False
        for k in kept:
            inter = min(sp.end, k.end) - max(sp.start, k.start)
            if inter <= 0:
                continue
            shorter = min(sp.end - sp.start, k.end - k.start)
            if k.category == sp.category or inter >= 0.7 * shorter:
                overlap = True
                break
        if not overlap:
            kept.append(sp)

    # 안전망: 아무것에도 안 걸린 8자리 이상 숫자
    for m in _iter("long_number", norm):
        s, e = m.start(), m.end()
        if any(min(e, k.end) > max(s, k.start) for k in kept):
            continue
        t = m.group(0)
        if is_date_like(t) or _is_money(norm, s, e):
            continue
        kept.append(Span("long_number", "low", s, e, orig[s:e]))

    return kept


# ---------- 이미지 전체 ----------

def _covered(a: Box, b: Box) -> bool:
    """두 박스 중 작은 쪽의 80% 이상이 겹치면 True."""
    iw = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]))
    ih = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    smaller = min(a[2] * a[3], b[2] * b[3]) or 1
    return iw * ih >= 0.8 * smaller


def join_same_row(lines: list[OcrLine]) -> list[OcrLine]:
    """OCR 이 한 문장을 같은 높이의 두 줄로 쪼갠 경우, 낱말 간격만큼 붙어 있으면 다시 잇는다."""
    out: list[OcrLine] = []
    for line in sorted((ln for ln in lines if ln.words), key=lambda ln: ln.box[0]):
        x, y, _, h = line.box
        for prev in out:
            px, py, pw, ph = prev.box
            small = min(h, ph)
            overlap = min(y + h, py + ph) - max(y, py)
            gap = x - (px + pw)
            if overlap >= 0.6 * small and max(h, ph) <= 1.8 * small and -0.2 * small <= gap <= 0.8 * small:
                prev.words.extend(line.words)
                break
        else:
            out.append(OcrLine(list(line.words)))
    out.sort(key=lambda ln: (ln.box[1], ln.box[0]))
    return out


def split_wide_gaps(lines: list[OcrLine]) -> list[OcrLine]:
    """한 줄 안에서 단어 사이가 크게 벌어지면(표의 다른 칸 등) 별도의 줄로 나눈다."""
    out: list[OcrLine] = []
    for line in lines:
        if not line.words:
            continue
        heights = sorted(w.box[3] for w in line.words)
        h = max(1, heights[len(heights) // 2])
        cur = [line.words[0]]
        for w in line.words[1:]:
            prev = cur[-1]
            if w.box[0] - (prev.box[0] + prev.box[2]) > 2 * h:
                out.append(OcrLine(cur))
                cur = [w]
            else:
                cur.append(w)
        out.append(OcrLine(cur))
    return out


def _repeated_names(lines: list[OcrLine], names: set[str]) -> list[tuple[Span, Box]]:
    """라벨 덕분에 찾은 이름이 다른 곳에 라벨 없이 또 나오면 그것도 찾는다."""
    out: list[tuple[Span, Box]] = []
    for name in names:
        p = re.compile(r"(?<![가-힣])(" + r"\s?".join(name) + r")"
                       r"(?:\s?(?:님|씨))?(?:이|가|은|는|을|를|의|과|와|도|께서|께|에게|한테)?(?![가-힣])")
        for line in lines:
            orig, owner = build_line(line)
            for m in p.finditer(orig):
                box = span_box(line, owner, m.start(1), m.end(1))
                if box:
                    out.append((Span("name", "medium", m.start(1), m.end(1), m.group(1)), box))
    return out


def detect(ocr: OcrResult, settings: Settings | None = None) -> list[Finding]:
    dictionary = build_dictionary(settings)
    disabled = set(settings.disabled_categories) if settings else set()
    raw: list[tuple[Span, Box]] = []
    lines = split_wide_gaps(join_same_row(ocr.lines))
    for i, line in enumerate(lines):
        if not line.words:
            continue
        orig, owner = build_line(line)
        norm = normalize(orig)
        ctx = context_text(lines, i)
        for sp in detect_line_spans(orig, norm, ctx, dictionary):
            box = span_box(line, owner, sp.start, sp.end)
            if box:
                raw.append((sp, box))

    # 표: 머리글(성명·생년월일·주소 …) 아래 같은 열의 값
    for cat, text, box in detect_table_cells(ocr):
        raw.append((Span(cat, "medium", 0, len(text), text, "auto"), box))
    # 폼: 왼쪽 라벨(이름·생년월일 …) 옆에 떨어져 있는 값
    for cat, text, box in detect_form_values(lines):
        raw.append((Span(cat, "medium", 0, len(text), text, "auto"), box))

    names = {re.sub(r"\s", "", sp.text) for sp, _ in raw if sp.category == "name" and sp.confidence == "medium"}
    raw.extend(_repeated_names(lines, {n for n in names if re.fullmatch(r"[가-힣]{3,4}", n)}))

    # 이미지 전체에서 겹치는 박스 정리: 우선순위 높은 것만 남긴다
    raw.sort(key=lambda t: PRIORITY.get(t[0].category, 99))
    findings: list[Finding] = []
    kept: list[tuple[str, Box]] = []
    for sp, box in raw:
        if sp.category in disabled:
            continue
        if any(iou(box, kb) >= 0.7 or (kc == sp.category and _covered(box, kb)) for kc, kb in kept):
            continue
        kept.append((sp.category, box))
        findings.append(Finding(
            id=uuid.uuid4().hex[:8],
            category=sp.category,
            label=label_of(sp.category),
            confidence=sp.confidence,  # type: ignore[arg-type]
            box=list(box),
            preview=make_preview(sp.category, sp.text),
            checked=sp.confidence in ("high", "medium"),
            source=sp.source,  # type: ignore[arg-type]
        ))
    findings.sort(key=lambda f: (f.box[1], f.box[0]))
    return findings


def find_same_text(ocr: OcrResult, query: str) -> list[Box]:
    """공백을 무시하고 query 가 들어 있는 위치의 단어 박스들."""
    q = re.sub(r"\s+", "", query)
    if not q:
        return []
    boxes: list[Box] = []
    for line in ocr.lines:
        orig, owner = build_line(line)
        compact_chars = [(i, c) for i, c in enumerate(orig) if not c.isspace()]
        compact = "".join(c for _, c in compact_chars).lower()
        start = 0
        while True:
            k = compact.find(q.lower(), start)
            if k < 0:
                break
            s = compact_chars[k][0]
            e = compact_chars[k + len(q) - 1][0] + 1
            b = span_box(line, owner, s, e)
            if b:
                boxes.append(b)
            start = k + 1
    return boxes
