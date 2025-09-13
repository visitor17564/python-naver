"""Cluster → Article ID 추출 파이프라인.

new.land.naver.com 의 /api/articles/clusters 응답 구조(가정):
  - clusters: [ { type: 'B' | 'A', lat, lon, count, articles: [...]?, articleNos: [...]? } ]
  - 또는 data 아래 중첩.

목표:
  1) bounds(좌표 박스) + zoom 으로 cluster 응답 호출
  2) 단일(article) 혹은 소규모 그룹에서 articleNo 식별
  3) articleNo 리스트 반환 (중복 제거)

주의:
  - 실제 키 이름은 HAR 기반으로 조정 필요 (articles, articleList 등 다양한 케이스 대응)
  - type == 'B'(버블) 은 확대 재귀 필요하지만 1차 버전에서는 건너뜀
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Dict, Any, Set
from .client import NaverLandClient


@dataclass
class ClusterResult:
    article_nos: List[str]
    raw: Dict[str, Any]


class ClusterArticleExtractor:
    def __init__(self, client: NaverLandClient):
        self.client = client

    def extract_article_nos(self, data: Dict[str, Any]) -> List[str]:
        candidates: Set[str] = set()
        if not isinstance(data, dict):
            return []
        # 여러 레이어에서 clusters 배열 찾기
        possible = []
        for key in ("clusters", "data", "result", "clusterList"):
            v = data.get(key)
            if isinstance(v, list):
                possible.append(v)
            elif isinstance(v, dict):
                # 한 단계 더 내려가 clusters 키가 있을 수 있음
                inner = v.get("clusters")
                if isinstance(inner, list):
                    possible.append(inner)
        if not possible:
            # fallback: 최상위 값들 중 list 를 전부 검사
            for v in data.values():
                if isinstance(v, list):
                    possible.append(v)

        def pick_from_item(item: Any):
            if not isinstance(item, dict):
                return
            # 직접 articleNo
            art = item.get("articleNo") or item.get("id")
            if art:
                candidates.add(str(art))
            # 리스트 속 articleNos
            for k in ("articleNos", "articleNoList", "articles", "articleList"):
                arr = item.get(k)
                if isinstance(arr, list):
                    for x in arr:
                        if isinstance(x, (str, int)):
                            candidates.add(str(x))
                        elif isinstance(x, dict):
                            a2 = x.get("articleNo") or x.get("id")
                            if a2:
                                candidates.add(str(a2))

        for arr in possible:
            if not isinstance(arr, list):
                continue
            for entry in arr:
                pick_from_item(entry)

        return sorted(candidates)

    def fetch_and_extract(
        self,
        *,
        top_lat: float,
        bottom_lat: float,
        left_lon: float,
        right_lon: float,
        zoom: int,
        trade_type: str | None = None,
        real_estate_type: str | None = None,
        cortar_no: str | None = None,
        prefetch_cortars: bool = False,
    ) -> ClusterResult:
        data = self.client.cluster_articles(
            top_lat=top_lat,
            bottom_lat=bottom_lat,
            left_lon=left_lon,
            right_lon=right_lon,
            zoom=zoom,
            trade_type=trade_type,
            real_estate_type=real_estate_type,
            prefetch_cortars=prefetch_cortars,
        ) or {}
        article_nos = self.extract_article_nos(data)
        return ClusterResult(article_nos=article_nos, raw=data)

__all__ = ["ClusterArticleExtractor", "ClusterResult"]
