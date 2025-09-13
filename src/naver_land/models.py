"""Data models for Naver Land collected entities.

HAR 분석으로 실제 필드가 확정되기 전 임시 스키마.
필드는 유연성을 위해 대부분 Optional 로 두고 raw(json) 전체를 보관.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, List
import time


@dataclass
class ArticleSummary:
    article_no: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    price: Optional[str] = None  # 원문 문자열 (ex: "3억5,000")
    trade_type: Optional[str] = None  # A1/B1/B2 ...
    real_estate_type: Optional[str] = None  # GM/SG/... 숙박업 관련 코드
    title: Optional[str] = None
    floor: Optional[str] = None
    area_m2: Optional[float] = None
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ArticleDetail:
    article_no: str
    description: Optional[str] = None
    images: List[str] = field(default_factory=list)
    options: Dict[str, Any] = field(default_factory=dict)
    raw: Dict[str, Any] = field(default_factory=dict)
    fetched_at: float = field(default_factory=time.time)


@dataclass
class FetchResult:
    articles: List[ArticleSummary] = field(default_factory=list)
    next_cursor: Optional[str] = None  # page / lastArticleNo / bounds hash 등 동적
    raw: Dict[str, Any] = field(default_factory=dict)


__all__ = [
    "ArticleSummary",
    "ArticleDetail",
    "FetchResult",
]
