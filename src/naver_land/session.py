import time
import random
import typing as t
import http.client
from dataclasses import dataclass, field
import urllib.parse
import requests
import json

# PHP 참고 (naver.php):
#  - 최초 https://new.land.naver.com/ 방문하여 세션 쿠키 확보 (initializeSession)
#  - 일부 기능은 legacy https://land.naver.com/ 도 같이 방문 (getNaverCookies)
#  - 429 발생 시 지연(requestDelay) 2배 증가 (최대 10)
#  - User-Agent 고정 (Chrome) -> 여기서는 풀을 만들어 회전 지원

UA_POOL = [
    # Desktop Chrome variants
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
    # Mobile (occasionally rotate to look like mobile navigation path)
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
]

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)

@dataclass
class ThrottleConfig:
    min_delay: float = 0.5
    max_delay: float = 1.5
    jitter: float = 0.2  # 비율

    def sleep(self):
        base = random.uniform(self.min_delay, self.max_delay)
        jitter_val = base * random.uniform(0, self.jitter)
        time.sleep(base + jitter_val)

@dataclass
class RetryConfig:
    # retries: 429 다발 시 조금 더 여유를 주기 위해 8로 확장
    retries: int = 8
    backoff: float = 1.6  # 살짝 증가 (기존 1.5)
    status_forcelist: t.Tuple[int, ...] = (429, 500, 502, 503, 504)

@dataclass
class LandSession:
    throttle: ThrottleConfig = field(default_factory=ThrottleConfig)
    retry: RetryConfig = field(default_factory=RetryConfig)
    session: requests.Session = field(default_factory=requests.Session)
    user_agent: str = DEFAULT_UA
    request_delay: float = 2.0  # PHP: 초기 5 → 여기선 더 빠르게 시작 후 동적 증가
    max_request_delay: float = 10.0
    last_request_ts: float = 0.0
    ua_index: int = 0
    bootstrapped: bool = False
    disable_throttle: bool = False
    # --- Network debug ---
    net_debug_enabled: bool = False
    net_log: list = field(default_factory=list)

    def set_user_agent(self, ua: str):
        self.user_agent = ua

    # ---- Rate limit (PHP requestDelay 유사) ---------------------------------
    def _sleep_rate(self):
        now = time.time()
        elapsed = now - self.last_request_ts
        if elapsed < self.request_delay:
            time.sleep(self.request_delay - elapsed)
        self.last_request_ts = time.time()

    def _penalize(self):
        # 2배 증가 (최대 max_request_delay)
        self.request_delay = min(self.request_delay * 2, self.max_request_delay)

    # ---- User-Agent 회전 ---------------------------------------------------
    def rotate_user_agent(self):
        self.ua_index = (self.ua_index + 1) % len(UA_POOL)
        self.user_agent = UA_POOL[self.ua_index]

    def reset(self):
        """세션 완전 재설정 (쿠키/UA 순환 초기화)."""
        try:
            self.session.close()
        except Exception:  # noqa: BLE001
            pass
        self.session = requests.Session()
        self.request_delay = 2.0
        self.last_request_ts = 0.0
        self.bootstrapped = False
        # 다음 요청에서 자연스럽게 bootstrap 호출 가능

    # ---- Bootstrap (legacy + new 도메인 방문) ------------------------------
    def bootstrap(self):
        """최초 쿠키 세트 확보. 이미 한번 수행하면 skip.

        순서:
          1) legacy https://land.naver.com/ (HEAD or GET) → 일부 공통 쿠키
          2) new    https://new.land.naver.com/ → 신규 도메인 쿠키/세션
        실패해도 치명적이지 않으나 상태코드 log 목적.
        """
        if self.bootstrapped:
            return
        for url in ["https://land.naver.com/", "https://new.land.naver.com/"]:
            try:
                self._sleep_rate()
                resp = self.session.get(
                    url,
                    headers={
                        "User-Agent": self.user_agent,
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                        "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
                        "Upgrade-Insecure-Requests": "1",
                        "Connection": "keep-alive",
                    },
                    timeout=15,
                )
                # 가끔 404 (보호) 나오면 UA 회전 후 한번 더 시도
                if resp.status_code == 404:
                    self.rotate_user_agent()
                    self._sleep_rate()
                    self.session.get(url, headers={"User-Agent": self.user_agent}, timeout=15)
                time.sleep(1)  # PHP initializeSession sleep
            except requests.RequestException:
                # 무시하고 다음으로 진행
                pass
        self.bootstrapped = True

    def _base_headers(self) -> dict:
        return {
            "User-Agent": self.user_agent,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
            "Connection": "keep-alive",
        }

    def request(
        self,
        method: str,
        url: str,
        *,
        params: t.Optional[dict] = None,
        headers: t.Optional[dict] = None,
        **kwargs,
    ) -> requests.Response:
        final_headers = self._base_headers()
        if headers:
            final_headers.update(headers)

        # 동적 Referer 세팅 (도메인 유지)
        if "Referer" not in final_headers:
            parsed = urllib.parse.urlparse(url)
            final_headers["Referer"] = f"{parsed.scheme}://{parsed.netloc}/"

        attempt = 0
        while True:
            # 두 가지 슬립: 글로벌 rateDelay + 소량의 jitter (throttle)
            if not self.disable_throttle:
                self._sleep_rate()
                self.throttle.sleep()
            attempt += 1
            start = time.time()
            try:
                # kwargs 에 timeout 이 이미 포함될 수 있으므로 중복 전달 피하기
                effective_timeout = kwargs.pop("timeout", 15)
                resp = self.session.request(
                    method, url, params=params, headers=final_headers, timeout=effective_timeout, **kwargs
                )
            except requests.RequestException:
                if self.net_debug_enabled:
                    self.net_log.append({
                        "ts": time.time(),
                        "method": method,
                        "url": url,
                        "error": True,
                        "attempt": attempt,
                    })
                if attempt > self.retry.retries:
                    raise
                time.sleep(self.retry.backoff ** attempt)
                continue
            elapsed = time.time() - start
            if self.net_debug_enabled:
                self.net_log.append({
                    "ts": start,
                    "method": method,
                    "url": url,
                    "status": resp.status_code,
                    "elapsed": round(elapsed, 3),
                    "attempt": attempt,
                    "ua": self.user_agent,
                })
            if resp.status_code in self.retry.status_forcelist:
                # 마지막 재시도 직전에 한 번 더 UA 회전 (중복 회전 방지용 조건)
                if resp.status_code == 429:
                    self.rotate_user_agent()
                    self._penalize()
                if attempt > self.retry.retries:
                    # 최종 실패 반환 전에 raise (기존 동작 유지)
                    resp.raise_for_status()
                retry_after = resp.headers.get("Retry-After")
                if retry_after:
                    try:
                        wait = float(retry_after)
                    except ValueError:
                        wait = self.retry.backoff ** attempt
                else:
                    # 429 비율이 높은 상황에서는 request_delay 를 최소 보장
                    wait = max(self.request_delay, self.retry.backoff ** attempt)
                # 상한선 살짝 랜덤 지터
                wait = wait + random.uniform(0, 0.3 * wait)
                time.sleep(wait)
                continue
            return resp

    # ---- Dynamic tuning (CLI fast/debug 모드 지원) -------------------------
    def tune(
        self,
        *,
        request_delay: float | None = None,
        max_request_delay: float | None = None,
        throttle_min: float | None = None,
        throttle_max: float | None = None,
        disable_throttle: bool | None = None,
    ):
        """Adjust runtime delays.

        Parameters
        ----------
        request_delay : base global delay between requests (rateDelay analog)
        max_request_delay : maximum rate delay ceiling
        throttle_min / throttle_max : fine grained random jitter window
        """
        if request_delay is not None:
            self.request_delay = max(0.0, request_delay)
        if max_request_delay is not None:
            self.max_request_delay = max_request_delay
        if throttle_min is not None:
            self.throttle.min_delay = max(0.0, throttle_min)
        if throttle_max is not None:
            self.throttle.max_delay = max(throttle_min or self.throttle.min_delay, throttle_max)
        if disable_throttle is not None:
            self.disable_throttle = disable_throttle

    # --- Network debug helpers ---------------------------------------------
    def enable_net_debug(self):
        self.net_debug_enabled = True
        self.net_log.clear()

    def dump_net_log(self, path: str):  # pragma: no cover (I/O helper)
        try:
            with open(path, "w", encoding="utf-8") as f:
                for entry in self.net_log:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:  # noqa: BLE001
            pass

__all__ = ["LandSession", "ThrottleConfig", "RetryConfig"]
