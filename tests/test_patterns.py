import pytest

from app.detect.normalize import normalize
from app.detect.validators import is_date_like, luhn_ok


@pytest.mark.parametrize("src", ["01O-1234-5678", "전화：010–1234ㅡ5678", "abc lI| 1l", "０１０", ""])
def test_normalize_keeps_length(src):
    assert len(normalize(src)) == len(src)


def test_normalize_fixes():
    assert normalize("01O-1234-5678") == "010-1234-5678"
    assert normalize("010–1234ㅡ5678") == "010-1234-5678"
    assert normalize("Ol0") == "010"
    assert normalize("Hello") == "Hello"   # 숫자와 붙어 있지 않으면 그대로


def test_luhn():
    assert luhn_ok("4111 1111 1111 1111")
    assert not luhn_ok("4111 1111 1111 1112")


def test_date_like():
    assert is_date_like("2026-12-18")
    assert not is_date_like("010-1234-5678")
