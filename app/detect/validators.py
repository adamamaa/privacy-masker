import re


def digits_only(s: str) -> str:
    return re.sub(r"\D", "", s)


def luhn_ok(number: str) -> bool:
    d = digits_only(number)
    if len(d) < 13:
        return False
    total = 0
    for i, ch in enumerate(reversed(d)):
        v = int(ch)
        if i % 2 == 1:
            v *= 2
            if v > 9:
                v -= 9
        total += v
    return total % 10 == 0


DATE_LIKE = re.compile(r"^(?:19|20)\d{2}\s?[-./]\s?\d{1,2}\s?[-./]\s?\d{1,2}$")


def is_date_like(s: str) -> bool:
    return bool(DATE_LIKE.match(s.strip()))
