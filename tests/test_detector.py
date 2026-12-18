import pytest

from app.detect.detector import detect, find_same_text
from app.schemas import MyInfoItem, Settings
from tests.helpers import make_ocr

POSITIVE = [
    ("연락처 010-0000-0000", "phone_mobile", "high"),
    ("010 0000 0000", "phone_mobile", "high"),
    ("01O-0000-0000", "phone_mobile", "high"),
    ("+82 10-0000-0000", "phone_mobile", "high"),
    ("02-123-4567", "phone_landline", "medium"),
    ("031)123-4567", "phone_landline", "medium"),
    ("900101-1234567", "rrn", "high"),
    ("900101-1******", "rrn", "high"),
    ("4111 1111 1111 1111", "card", "high"),
    ("1234-****-****-5678", "card", "high"),
    ("국민은행 123456-01-123456", "account", "high"),
    ("카카오뱅크 3333012345678", "account", "medium"),
    ("test.user@example.com", "email", "high"),
    ("여권번호 M123A4567", "passport", "high"),
    ("11-22-333333-44", "driver", "high"),
    ("12가 3456", "car_plate", "medium"),
    ("서울특별시 강남구 테헤란로 123", "address", "medium"),
    ("101동 1203호", "address", "medium"),
    ("생년월일: 1990.01.01", "birth", "medium"),
    ("예금주: 홍길동", "name", "medium"),
    ("김철수님 안녕하세요", "name", "low"),
    ("CJ대한통운 운송장 000000000000", "tracking", "medium"),
    ("접속 IP 192.168.0.1", "ip", "medium"),
]


@pytest.mark.parametrize("line,cat,conf", POSITIVE)
def test_positive(line, cat, conf):
    found = detect(make_ocr([line]))
    hits = [f for f in found if f.category == cat]
    assert hits, f"{line!r} 에서 {cat} 를 못 찾음: {[(f.category, f.preview) for f in found]}"
    assert hits[0].confidence == conf
    assert hits[0].checked == (conf != "low")


NEGATIVE = [
    ("주문일 2026-12-18", set()),
    ("결제금액 1,250,000원", set()),
    ("포인트 12345678원", set()),
    ("고객님 안녕하세요", set()),
    ("선생님 감사합니다", set()),
    ("1990.01.01 가입", set()),
    ("오후 3:30 도착", set()),
    ("택배로 3개 보냈어요", set()),
    ("대표번호 1588-1234", {"long_number"}),
    ("4111 1111 1111 1112", {"long_number"}),
]


@pytest.mark.parametrize("line,allowed", NEGATIVE)
def test_negative(line, allowed):
    found = detect(make_ocr([line]))
    for f in found:
        assert f.category in allowed and f.confidence == "low", (line, f.category, f.preview)


def test_name_box_only_covers_name():
    ocr = make_ocr(["예금주: 홍길동"])
    f = [x for x in detect(ocr) if x.category == "name"][0]
    name_word = ocr.lines[0].words[1]
    assert f.box == list(name_word.box)


def test_bank_keyword_on_previous_line():
    found = detect(make_ocr(["신한은행", "110-123-456789"]))
    acc = [f for f in found if f.category == "account"]
    assert acc and acc[0].confidence == "high"


def test_my_info_dictionary():
    s = Settings(my_info=[MyInfoItem(kind="phone", value="01000000000"),
                          MyInfoItem(kind="name", value="이몽룡")])
    found = detect(make_ocr(["연락 010-0000-0000", "이몽룡 드림"]), s)
    cats = {f.category for f in found}
    assert "my_info" in cats
    assert sum(1 for f in found if f.category == "my_info") == 2


def test_custom_keyword_and_disabled():
    s = Settings(custom_keywords=["앤트로픽"], disabled_categories=["phone_mobile"])
    found = detect(make_ocr(["앤트로픽 직원 010-0000-0000"]), s)
    cats = {f.category for f in found}
    assert "custom" in cats and "phone_mobile" not in cats


def test_preview_hides_middle():
    f = detect(make_ocr(["010-0000-0000"]))[0]
    assert f.preview == "010-****-**00"
    assert "0000" not in f.preview


def test_same_text():
    ocr = make_ocr(["안녕 홍길동", "홍 길동 님"])
    assert len(find_same_text(ocr, "홍길동")) == 2


def test_label_followed_by_another_label_is_not_name():
    found = detect(make_ocr(["담당자 연락처 010-0000-0000"]))
    assert not [f for f in found if f.category == "name"]


@pytest.mark.parametrize("line,cat", [
    ("주소 서 울 특 별시 마포구 월드컵북로 396", "address"),
    ("수 령 인 : 이 몽 룡", "name"),
    ("국 민 은 행 123456-01-123456", "account"),
])
def test_spaced_hangul(line, cat):
    found = detect(make_ocr([line]))
    assert any(f.category == cat for f in found), [(f.category, f.preview) for f in found]


def test_address_does_not_spill_into_next_cell():
    from app.ocr.base import OcrLine, OcrResult, OcrWord
    words = [OcrWord("서울특별시", (10, 10, 50, 20)), OcrWord("강남구", (70, 10, 30, 20)),
             OcrWord("테헤란로", (110, 10, 40, 20)), OcrWord("123", (160, 10, 30, 20)),
             OcrWord("2024-01-05", (400, 10, 100, 20))]   # 멀리 떨어진 다른 칸
    found = detect(OcrResult(600, 50, [OcrLine(words)]))
    addr = [f for f in found if f.category == "address"][0]
    assert addr.box[0] + addr.box[2] <= 190
