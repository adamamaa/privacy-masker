"""카테고리 표. 순서 = 우선순위 (위쪽이 높음)."""

CATEGORIES: list[dict] = [
    {"key": "my_info", "label": "내 정보", "color": "#E11D48"},
    {"key": "custom", "label": "사용자 키워드", "color": "#DB2777"},
    {"key": "rrn", "label": "주민·외국인등록번호", "color": "#DC2626"},
    {"key": "card", "label": "카드번호", "color": "#EA580C"},
    {"key": "phone_mobile", "label": "휴대전화", "color": "#2563EB"},
    {"key": "phone_landline", "label": "일반전화", "color": "#3B82F6"},
    {"key": "driver", "label": "운전면허번호", "color": "#B91C1C"},
    {"key": "passport", "label": "여권번호", "color": "#9333EA"},
    {"key": "account", "label": "계좌번호", "color": "#16A34A"},
    {"key": "email", "label": "이메일", "color": "#0891B2"},
    {"key": "id_number", "label": "회원·고객번호", "color": "#0D9488"},
    {"key": "tracking", "label": "송장번호", "color": "#CA8A04"},
    {"key": "car_plate", "label": "차량번호", "color": "#65A30D"},
    {"key": "address", "label": "주소", "color": "#7C3AED"},
    {"key": "birth", "label": "생년월일", "color": "#C026D3"},
    {"key": "name", "label": "이름", "color": "#F59E0B"},
    {"key": "ip", "label": "IP 주소", "color": "#64748B"},
    {"key": "long_number", "label": "기타 긴 숫자", "color": "#94A3B8"},
    {"key": "same_text", "label": "같은 글자", "color": "#0F766E"},
    {"key": "manual", "label": "직접 지정", "color": "#111827"},
]

BY_KEY = {c["key"]: c for c in CATEGORIES}
PRIORITY = {c["key"]: i for i, c in enumerate(CATEGORIES)}


def label_of(key: str) -> str:
    return BY_KEY.get(key, {"label": key})["label"]
