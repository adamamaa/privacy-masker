"""라벨이 왼쪽, 값이 오른쪽에 떨어져 있는 폼 화면과 OCR 오인식 대응 테스트."""
import pytest

from app.detect.detector import detect
from app.ocr.base import OcrLine, OcrResult, OcrWord
from tests.helpers import make_ocr
from tests.test_table import cell_ocr


def cats(ocr):
    return [f.category for f in detect(ocr)]


@pytest.mark.parametrize("label,value,cat", [
    ("이름", "홍길동", "name"),
    ("예금주", "홍길동", "name"),
    ("이름", "서 추 右들", "name"),             # 값 일부가 한자로 잘못 읽힌 경우
    ("생년월일", "1990.01 .01", "birth"),
    ("주민등록번호", "950505-2", "rrn"),        # 뒤쪽 ****** 를 OCR 이 빠뜨린 경우
    ("운송장번호", "0000 0000 0000", "tracking"),
])
def test_value_right_of_label(label, value, cat):
    found = detect(cell_ocr([[(10, label), (300, value)]]))
    hits = [f for f in found if f.category == cat]
    assert hits and hits[0].checked, [(f.category, f.preview) for f in found]
    assert hits[0].box[0] >= 300, "라벨은 가리지 않는다"


def test_two_columns_per_row():
    ocr = cell_ocr([[(10, "이름"), (200, "홍길동"), (500, "생년월일"), (700, "1990.01.01")],
                    [(10, "일반전화"), (200, "02-000-0000"), (500, "비고"), (700, "없음")]])
    assert sorted(cats(ocr)) == ["birth", "name", "phone_landline"]


@pytest.mark.parametrize("garbled", ["XH 녀 우」 이", "人HE러우!이", "AH 녀 유」 이"])
def test_date_next_to_garbled_label_is_birth(garbled):
    assert cats(cell_ocr([[(10, garbled), (300, "1990.01.01")]])) == ["birth"]


@pytest.mark.parametrize("label,value", [
    ("가입일", "2024.01.05"),
    ("최종 로그인", "2024.01.05"),
    ("이름", "성별"),
    ("담당자", "변경"),
    ("성명", "주민등록번호"),
    ("주소", "가입일자"),
])
def test_form_negative(label, value):
    assert cats(cell_ocr([[(10, label), (300, value)]])) == []


def test_same_name_is_found_elsewhere():
    found = detect(make_ocr(["예금주: 홍길동", "홍길동", "홍길동님이 문의", "홍길동전 독후감"]))
    ys = sorted(f.box[1] for f in found if f.category == "name")
    assert ys == [10, 40, 70]


@pytest.mark.parametrize("line", ["성춘향 님이 대신 문의함", "김철수씨가 보냄", "김철수님께 전달"])
def test_honorific_with_particle(line):
    assert cats(make_ocr([line])) == ["name"]


@pytest.mark.parametrize("line", ["고객님이 문의함", "선생님께 전달", "오늘 날씨가 좋다"])
def test_honorific_with_particle_negative(line):
    assert cats(make_ocr([line])) == []


def test_address_split_into_two_ocr_lines_on_same_row():
    left = OcrLine([OcrWord("서울특별시", (97, 1225, 143, 29)), OcrWord("마포구", (260, 1225, 84, 29)),
                    OcrWord("가상로", (360, 1225, 85, 29))])
    right = OcrLine([OcrWord("123,", (461, 1229, 53, 26)), OcrWord("101동", (530, 1226, 76, 27)),
                     OcrWord("1203호", (622, 1226, 93, 25))])
    addr = [f for f in detect(OcrResult(1600, 1570, [left, right])) if f.category == "address"]
    assert any(f.box[0] <= 97 and f.box[0] + f.box[2] >= 715 for f in addr)


def test_form_row_is_not_table_header():
    found = detect(make_ocr(["주소 서울특별시 마포구 월드컵북로 396", "상세주소 101동 1203호", "결제금액 25,000원"]))
    assert [f.category for f in found] == ["address", "address"]
    assert all(f.box[1] < 70 for f in found), "결제금액 줄은 가리지 않는다"
    assert found[1].box[0] > 10, "상세주소 라벨은 가리지 않는다"
