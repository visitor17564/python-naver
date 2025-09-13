# 카테고리 / 유형 코드 후보 (관찰 + 추후 보강)
REAL_ESTATE_CATEGORY_CODES = {
    # 주거
    "APT": "아파트",
    "JGC": "재건축",
    "ABYG": "아파트분양권",
    "VL": "빌라",
    "YR": "연립",
    "DSD": "다세대",
    "OPST": "오피스텔",
    "OR": "원룸",
    # 숙박/상업 가능성 코드 (실제 확인 필요)
    "HOJT": "한옥주택/기타?",
    "SGJT": "상가주택?",
    "JWJT": "?",
    "SG": "상가",
    "GM": "근린생활시설?",
    # 추후 확인
}

# 거래 유형 코드 추정 (A1 매매, B1 전세, B2 월세, B3 단기?)
DEAL_TYPE_CODES = {
    "A1": "매매",
    "B1": "전세",
    "B2": "월세",
    "B3": "단기임대",
}

__all__ = [
    "REAL_ESTATE_CATEGORY_CODES",
    "DEAL_TYPE_CODES",
]
