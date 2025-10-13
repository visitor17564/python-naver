"""High-level client for Naver Land endpoints (mirrors PHP NaverService patterns).

기능:
 - 세션 초기화 (initialize_session): 기본 페이지 방문으로 쿠키 확보
 - rate limit (PHP 대비: 최소 간격 + 429 발생 시 지연 증가)
 - 공통 헤더 구성
 - 주요 엔드포인트 헬퍼: overview, search, autocomplete, raw GET
 - 여관/모텔(예: offices 페이지) 접근을 위한 raw fetch 스텁

주의:
 - 실제 여관/모텔 코드 파라미터 확인 후 office 목록 API 메서드 확장 예정
 - 지수적 backoff 은 RetryConfig + 내부 429 처리 결합
"""

from __future__ import annotations

import time
import typing as t
import logging
from dataclasses import dataclass, field
from .session import LandSession

log = logging.getLogger(__name__)

BASE_NEW = "https://new.land.naver.com"
BASE_MOBILE = "https://m.land.naver.com"


@dataclass
class RateLimiter:
    """단순 시간 간격 + 동적 증가.

    PHP 코드:
      self::$requestDelay 기본 5초, 429면 최대 10까지 2배씩 증가
    여기서는:
      base_delay (기본 1~2초) + penalty (429 시 min(base*2, max_delay))
    """

    delay: float = 2.0
    max_delay: float = 10.0
    last_request_ts: float = 0.0

    def sleep(self):
        now = time.time()
        elapsed = now - self.last_request_ts
        if elapsed < self.delay:
            to_sleep = self.delay - elapsed
            time.sleep(to_sleep)
        self.last_request_ts = time.time()

    def penalize(self):
        self.delay = min(self.delay * 2, self.max_delay)
        log.warning("Rate limited – increasing delay to %.2fs", self.delay)


@dataclass
class NaverLandClient:
    session: LandSession = field(default_factory=LandSession)
    rate_limiter: RateLimiter = field(default_factory=RateLimiter)
    quick_fail: bool = False  # 404/429 연속 시 즉시 포기
    request_timeout: float = 8.0
    max_retries: int = 3
    status_log: list = field(default_factory=list)
    debug_net: bool = False

    # --- Dynamic helpers ---------------------------------------------------
    def tune_rate_limiter(self, *, delay: float | None = None, max_delay: float | None = None):
        """조정: fuzz / fast 모드에서 rate_limiter (클래이언트 레벨) 지연 단축.

        Parameters
        ----------
        delay : 새 기본 sleep 간격
        max_delay : 429 페널티 상승 한도
        """
        if delay is not None:
            self.rate_limiter.delay = max(0.0, delay)
        if max_delay is not None:
            self.rate_limiter.max_delay = max_delay

    def initialize_session(self):
        """쿠키/초기 세션 확보.

        확장:
          1) LandSession.bootstrap() 호출 (legacy + new 도메인 순회)
          2) 필요 시 추가 초기 페이지(hit)로 세션 강화
        """
        # (잘못된 들여쓰기/잔여 코드 제거됨)
        self.session.bootstrap()
        # 추가로 new 루트 한 번 더 시도 (404 회피를 위한 UA 회전 기회)
        url = f"{BASE_NEW}/"
        resp = self.session.request(
            "GET",
            url,
            headers={
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                "Upgrade-Insecure-Requests": "1",
            },
        )
        if resp.status_code != 200:
            log.warning("initialize_session non-200: %s", resp.status_code)
        time.sleep(0.5)

    # 공통 헤더 구성 (PHP getCommonHeaders 참고)
    def _json_headers(self, referer: str) -> dict:
        return {
            "Accept": "application/json, text/plain, */*",
            "Referer": referer,
            "Origin": BASE_NEW,
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Requested-With": "XMLHttpRequest",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-Dest": "empty",
            "Accept-Encoding": "gzip, deflate, br",
        }

    def _handle_rate(self, resp):
        if resp.status_code == 429:
            self.rate_limiter.penalize()

    def _get_json(self, url: str, referer: str) -> t.Optional[t.Any]:
        referer_candidates = [referer, f"{BASE_NEW}/", f"{BASE_NEW}/offices"]
        last_err_status = None
        for r_idx, ref in enumerate(referer_candidates):
            attempts = 0
            while attempts < self.max_retries:
                attempts += 1
                self.rate_limiter.sleep()
                try:
                    resp = self.session.request(
                        "GET",
                        url,
                        headers=self._json_headers(ref),
                        timeout=self.request_timeout,
                    )
                except Exception as e:  # noqa: BLE001
                    # 네트워크 레벨 예외 (연결/타임아웃 등) status_log 에도 남긴다.
                    self.status_log.append({
                        "url": url,
                        "referer": ref,
                        "status": "exception",
                        "attempt": attempts,
                        "error": str(e)[:200],
                    })
                    if attempts >= self.max_retries:
                        break
                    continue
                self._handle_rate(resp)
                # 상태 로그 기록
                snippet = None
                ctype = resp.headers.get("Content-Type", "")
                if resp.status_code != 200 and "text/html" in ctype.lower():
                    try:
                        snippet = resp.text[:120]
                    except Exception:  # noqa: BLE001
                        snippet = None
                self.status_log.append({
                    "url": url,
                    "referer": ref,
                    "status": resp.status_code,
                    "attempt": attempts,
                    "htmlSnippet": snippet,
                    "contentType": resp.headers.get("Content-Type"),
                })
                if resp.status_code != 200:
                    last_err_status = resp.status_code
                    if self.quick_fail and resp.status_code in (404, 403):
                        return None
                    # 429 는 rate_limiter 가 delay 증가했을 가능성, 빠른 회전 후 재시도
                    if resp.status_code == 429:
                        self.session.rotate_user_agent()
                    if attempts >= self.max_retries:
                        break
                    continue
                try:
                    return resp.json()
                except Exception as e:  # noqa: BLE001
                    log.warning("JSON parse error (%s) attempt=%s", e, attempts)
                    # raw text snippet (앞부분) 추가 저장
                    try:
                        raw_snip = resp.text[:200]
                    except Exception:  # noqa: BLE001
                        raw_snip = None
                    self.status_log.append({
                        "url": url,
                        "referer": ref,
                        "status": resp.status_code,
                        "attempt": attempts,
                        "jsonParseError": str(e)[:120],
                        "rawSnippet": raw_snip,
                    })
                    if attempts >= self.max_retries:
                        break
            # 다음 referer 후보 시도
        if last_err_status is not None:
            log.error("GET %s final status=%s (all referers tried)", url, last_err_status)
        return None

    # ------------------------------------------------------------------
    # Prefetch cortars (지도 경계/행정구 최적화용)
    # ------------------------------------------------------------------
    def prefetch_cortars(self, *, center_lat: float, center_lon: float, zoom: int) -> bool:
        url = f"{BASE_NEW}/api/cortars?centerLat={center_lat}&centerLon={center_lon}&zoom={zoom}"
        ref = f"{BASE_NEW}/offices?ms={center_lat},{center_lon},{zoom}"
        data = self._get_json(url, ref)
        ok = isinstance(data, dict) and any(k for k in data.keys())
        if not ok:
            self.status_log.append({
                "url": url,
                "status": "prefetch-empty",
                "zoom": zoom,
            })
        else:
            self.status_log.append({
                "url": url,
                "status": "prefetch-ok",
                "zoom": zoom,
            })
        return ok

    # API 메서드들 ---------------------------------------------------------
    def get_overview(self, complex_id: int | str) -> t.Optional[dict]:
        url = f"{BASE_NEW}/api/complexes/overview/{complex_id}"
        ref = f"{BASE_NEW}/complexes/{complex_id}"
        return self._get_json(url, ref)

    def search_keyword(self, keyword: str) -> t.Optional[dict]:
        url = f"{BASE_NEW}/api/search?keyword={keyword}"
        ref = f"{BASE_NEW}/?keyword={keyword}"
        return self._get_json(url, ref)

    def autocomplete(self, keyword: str) -> t.Optional[t.Any]:
        url = f"{BASE_NEW}/api/autocomplete?keyword={keyword}"
        ref = f"{BASE_NEW}/"
        return self._get_json(url, ref)

    # Offices (여관/모텔 등 상업시설) 관련 초기 접근: 직접 페이지 진입으로 쿠키/동적 토큰 확보
    def raw_office_page(self, lat: float, lon: float, zoom: int = 15, a: str = "GM:SG", b: str = "A1", e: str = "RETAIL", ad: bool = True, article_no: str | None = None) -> int:
        params = {
            "ms": f"{lat},{lon},{zoom}",
            "a": a,
            "b": b,
            "e": e,
            "ad": str(ad).lower(),
        }
        if article_no:
            params["articleNo"] = article_no
        query = "&".join(f"{k}={v}" for k, v in params.items())
        url = f"{BASE_NEW}/offices?{query}"
        self.rate_limiter.sleep()
        resp = self.session.request("GET", url, headers={
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Upgrade-Insecure-Requests": "1",
        })
        self._handle_rate(resp)
        return resp.status_code

    # 확장 예정: 실제 오피스/상가 매물 목록 JSON 엔드포인트 식별 후 구현
    # def list_office_articles(...): pass

    # ------------------------------------------------------------------
    # 실제 HAR 기반 엔드포인트 (1차 추출)
    # /api/articles (cortarNo + page) /api/articles/clusters (bounds + zoom)
    # ------------------------------------------------------------------
    def list_articles(
        self,
        *,
        cortar_no: str,
        page: int = 1,
        trade_type: str | None = None,
        real_estate_type: str | None = None,
        order: str = "rank",  # 추정: rank / date 등
        show_article: bool = True,
        same_address_group: bool = True,
        area_min: int | None = None,
        area_max: int | None = None,
        price_min: int | None = None,
        price_max: int | None = None,
        rent_price_min: int | None = None,
        rent_price_max: int | None = None,
        price_type: str | None = None,
        tag: str | None = None,
    ) -> t.Optional[dict]:
        """/api/articles 목록 호출.

        HAR 파라미터:
          cortarNo, page, order, tradeType, realEstateType, price/area/rent/priceType, showArticle, sameAddressGroup, tag
        불확실한 값은 전달된 경우만 query 에 포함.
        """
        base = f"{BASE_NEW}/api/articles"
        params: dict[str, t.Any] = {
            "cortarNo": cortar_no,
            "page": page,
            "order": order,
            "showArticle": str(show_article).lower(),
            "sameAddressGroup": str(same_address_group).lower(),
        }
        if trade_type:
            params["tradeType"] = trade_type
        if real_estate_type:
            params["realEstateType"] = real_estate_type
        if area_min is not None:
            params["areaMin"] = area_min
        if area_max is not None:
            params["areaMax"] = area_max
        if price_min is not None:
            params["priceMin"] = price_min
        if price_max is not None:
            params["priceMax"] = price_max
        if rent_price_min is not None:
            params["rentPriceMin"] = rent_price_min
        if rent_price_max is not None:
            params["rentPriceMax"] = rent_price_max
        if price_type:
            params["priceType"] = price_type
        if tag:
            params["tag"] = tag

        query = "&".join(f"{k}={v}" for k, v in params.items())
        url = f"{base}?{query}"
        ref = f"{BASE_NEW}/offices"  # 대략적인 referer
        return self._get_json(url, ref)

    def cluster_articles(
        self,
        *,
        top_lat: float,
        bottom_lat: float,
        left_lon: float,
        right_lon: float,
        zoom: int,
        trade_type: str | None = None,
        real_estate_type: str | None = None,
        show_article: bool = True,
        same_address_group: bool = True,
        prefetch_cortars: bool = False,
    ) -> t.Optional[dict]:
        """/api/articles/clusters 한 경로만 호출 (추측/variants 제거).

        실측(브라우저 인터셉트)로 확정된 파라미터만 유지할 예정.
        """
        params: dict[str, t.Any] = {
            "topLat": top_lat,
            "bottomLat": bottom_lat,
            "leftLon": left_lon,
            "rightLon": right_lon,
            "zoom": zoom,
            "showArticle": str(show_article).lower(),
            "sameAddressGroup": str(same_address_group).lower(),
        }
        if trade_type:
            params["tradeType"] = trade_type
        if real_estate_type:
            params["realEstateType"] = real_estate_type
        ref = f"{BASE_NEW}/offices"
        self.status_log.clear()
        if prefetch_cortars:
            center_lat = (top_lat + bottom_lat) / 2.0
            center_lon = (left_lon + right_lon) / 2.0
            self.prefetch_cortars(center_lat=center_lat, center_lon=center_lon, zoom=zoom)
        base = f"{BASE_NEW}/api/articles/clusters"
        query = "&".join(f"{k}={v}" for k, v in params.items())
        url = f"{base}?{query}"
        data = self._get_json(url, ref)
        if data:
            if isinstance(data, list) and not data:
                self.status_log.append({
                    "url": url,
                    "status": 200,
                    "emptyCluster": True,
                })
            elif isinstance(data, dict):
                cluster_keys = [k for k in data.keys() if any(x in k.lower() for x in ("cluster", "marker", "article"))]
                if not cluster_keys:
                    self.status_log.append({
                        "url": url,
                        "status": 200,
                        "emptyCluster": True,
                        "keys": list(data.keys())[:8],
                    })
        return data

    # 상세 API는 HAR 캡처에 직접 노출되지 않았으므로 추후 식별 필요.
    # 일단 추정 경로 placeholder (/api/articles/{articleNo})
    def get_article_detail(self, article_no: str) -> t.Optional[dict]:
        url = f"{BASE_NEW}/api/articles/{article_no}"  # 실제 경로 다를 수 있음
        ref = f"{BASE_NEW}/offices/{article_no}"
        return self._get_json(url, ref)

__all__ = ["NaverLandClient"]
