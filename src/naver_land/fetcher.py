"""Fetcher abstraction & placeholder implementations.

실제 endpoint 는 HAR 분석 후 연결 예정.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
import time
import random
import requests
from typing import Iterable, Optional
from .models import FetchResult, ArticleSummary, ArticleDetail
from .client import NaverLandClient


class BaseArticleFetcher(ABC):
    def __init__(self, client: NaverLandClient):
        self.client = client

    @abstractmethod
    def fetch_once(self, cursor: Optional[str] = None) -> FetchResult:  # pragma: no cover - abstract
        ...

    def iter_all(self, max_pages: int = 100, *, progress: bool = False) -> Iterable[ArticleSummary]:
        cursor = None
        pages = 0
        while pages < max_pages:
            result = self.fetch_once(cursor)
            if progress:
                print(f"[fetch] page={pages+1} articles={len(result.articles)} next={bool(result.next_cursor)}")
            for a in result.articles:
                yield a
            pages += 1
            if not result.next_cursor:
                break
            cursor = result.next_cursor


class OfficeListFetcher(BaseArticleFetcher):
    """/api/articles 기반 페이지 단위 목록 수집.

    가정:
      - API 응답 구조에 articles (list) 혹은 articleList 유사 키 존재
      - page 파라미터 1부터 증가, 더 이상 항목 없으면 빈 리스트
    """

    def __init__(self, client: NaverLandClient, cortar_no: str, trade_type: str | None = None, real_estate_type: str | None = None, max_pages: int = 100):
        super().__init__(client)
        self.cortar_no = cortar_no
        self.trade_type = trade_type
        self.real_estate_type = real_estate_type
        self.max_pages = max_pages
        self._page = 1

    def fetch_once(self, cursor: Optional[str] = None) -> FetchResult:  # noqa: D401
        if self._page > self.max_pages:
            return FetchResult()

        attempts = 0
        hard_429_count = 0
        while True:
            attempts += 1
            try:
                data = self.client.list_articles(
                    cortar_no=self.cortar_no,
                    page=self._page,
                    trade_type=self.trade_type,
                    real_estate_type=self.real_estate_type,
                ) or {}
                break
            except requests.HTTPError as e:  # noqa: PERF203
                resp = getattr(e, 'response', None)
                status = getattr(resp, 'status_code', None)
                if status == 429 and attempts <= 6:
                    # 가변 backoff (기존 rate_limiter 사용 + 랜덤 지터)
                    self.client.rate_limiter.penalize()
                    sleep_s = self.client.rate_limiter.delay + random.uniform(0.5, 1.5)
                    time.sleep(sleep_s)
                    hard_429_count += 1
                    # 반복된 429 누적 시 세션 재초기화 시도
                    if hard_429_count in (3, 5):
                        try:
                            self.client.session.reset()
                            self.client.initialize_session()
                        except Exception:
                            pass
                    continue
                # 기타 재시도 한계 방지 (무한 루프 안전장치)
                if attempts > 10:
                    raise
                raise
        # 추정 구조 탐색
        raw_list = None
        for key in ("articles", "articleList", "list", "result"):
            v = data.get(key)
            if isinstance(v, list):
                raw_list = v
                break
        articles: list[ArticleSummary] = []
        if raw_list:
            for item in raw_list:
                if not isinstance(item, dict):
                    continue
                article_no = str(item.get("articleNo") or item.get("id") or "")
                if not article_no:
                    continue
                articles.append(
                    ArticleSummary(
                        article_no=article_no,
                        price=item.get("priceString") or item.get("dealPrice") or None,
                        trade_type=item.get("tradeType") or item.get("tradeTypeCode"),
                        real_estate_type=item.get("realEstateType") or item.get("realEstateTypeCode"),
                        latitude=item.get("latitude"),
                        longitude=item.get("longitude"),
                        title=item.get("articleName") or item.get("title"),
                        raw=item,
                    )
                )
        page_before = self._page
        self._page += 1
        next_cursor = str(self._page) if articles else None
        return FetchResult(articles=articles, next_cursor=next_cursor, raw={"page": page_before, "raw": data})


class DetailFetcher:
    """상세 페이지 JSON 호출을 감싸는 헬퍼 (엔드포인트 확정 전)."""

    def __init__(self, client: NaverLandClient):
        self.client = client

    def fetch_detail(self, article_no: str) -> ArticleDetail:
        data = self.client.get_article_detail(article_no) or {"articleNo": article_no}
        images = []
        if isinstance(data, dict):
            # 추정 키들
            imgs = data.get("images") or data.get("imageList") or []
            if isinstance(imgs, list):
                for im in imgs:
                    if isinstance(im, str):
                        images.append(im)
                    elif isinstance(im, dict):
                        url = im.get("url") or im.get("imageUrl")
                        if url:
                            images.append(url)
        return ArticleDetail(article_no=article_no, images=images, raw=data)


__all__ = [
    "BaseArticleFetcher",
    "OfficeListFetcher",
    "DetailFetcher",
]
