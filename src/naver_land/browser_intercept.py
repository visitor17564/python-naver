"""실시간 브라우저 인터셉트 스크립트

목표:
  - headful Chromium 에서 사용자가 new.land.naver.com/offices 지도를 직접 이동/필터 변경
  - /api/articles, /api/articles/clusters, /api/cortars 등 XHR 요청/응답을 즉시 가로채 JSONL 로 저장
  - 실제 파라미터 / 응답 키 / articleNo / cluster 구조를 '추측 없이' 확보

사용예:
  python -m naver_land.browser_intercept --output capture.jsonl --duration 180

절차:
  1. 페이지 로드 후 콘솔 안내 출력
  2. 사용자는 지도 이동/확대/필터 선택 (약 duration 초)
  3. 스크립트는 요청/응답 기록 (중복 URL 은 latest 로 갱신, 모두 JSONL append)
  4. 종료 시 summary 출력

저장 레코드 필드:
  type: request|response
  method, url, ts, status, contentType, body(json decode 시도)
  derived.articleNos, derived.clusterKeys 등
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List

from playwright.async_api import async_playwright

TARGET_PATTERNS = [
    re.compile(r"/api/articles(?:/clusters)?"),
    re.compile(r"/api/cortars"),
    re.compile(r"/api/complexes"),
]


def match_target(url: str) -> bool:
    return any(p.search(url) for p in TARGET_PATTERNS)


def derive_fields(body: Any) -> Dict[str, Any]:
    if not isinstance(body, (dict, list)):
        return {}
    derived: Dict[str, Any] = {}
    article_nos: List[str] = []
    cluster_keys: List[str] = []
    def scan(obj: Any):
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl = k.lower()
                if any(x in kl for x in ("cluster", "marker")):
                    if k not in cluster_keys:
                        cluster_keys.append(k)
                if k in ("articleNo", "id") and isinstance(v, (int, str)):
                    s = str(v)
                    if s not in article_nos:
                        article_nos.append(s)
                if isinstance(v, (dict, list)):
                    scan(v)
        elif isinstance(obj, list):
            for it in obj:
                scan(it)
    scan(body)
    if article_nos:
        derived["articleNos"] = article_nos[:200]
    if cluster_keys:
        derived["clusterKeys"] = cluster_keys[:50]
    return derived


async def run(headless: bool, output: Path, duration: int):
    from datetime import datetime
    started = time.time()
    count_req = 0
    count_resp = 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=headless,
                                           args=["--disable-blink-features=AutomationControlled"])  # 약간의 탐지 회피
        context = await browser.new_context()
        page = await context.new_page()

        f = output.open("a", encoding="utf-8")

        async def log_json(record: Dict[str, Any]):
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()

        # --- Event handlers (async) --------------------------------------
        async def _on_request(req):  # type: ignore
            nonlocal count_req
            try:
                url = req.url
                if not match_target(url):
                    return
                count_req += 1
                # headers: best-effort (all_headers는 async) → 시도, 실패 시 생략
                hdrs = None
                try:
                    hdrs = await req.all_headers()
                except Exception:  # noqa: BLE001
                    pass
                rec = {
                    "type": "request",
                    "ts": time.time(),
                    "method": req.method,
                    "url": url,
                }
                if hdrs:
                    rec["headers"] = hdrs
                await log_json(rec)
            except Exception as e:  # noqa: BLE001
                # 조용히 무시 (인터셉트 안정성 우선)
                pass

        async def _on_response(resp):  # type: ignore
            nonlocal count_resp
            try:
                url = resp.url
                if not match_target(url):
                    return
                status = resp.status
                ctype = resp.headers.get("content-type", "")
                body_obj: Any = None
                text_snip = None
                if "application/json" in ctype.lower():
                    try:
                        body_obj = await resp.json()
                    except Exception:  # noqa: BLE001
                        try:
                            raw_txt = await resp.text()
                            text_snip = raw_txt[:400]
                        except Exception:  # noqa: BLE001
                            pass
                else:
                    try:
                        raw_txt = await resp.text()
                        text_snip = raw_txt[:400]
                    except Exception:  # noqa: BLE001
                        pass
                derived = derive_fields(body_obj) if body_obj else {}
                count_resp += 1
                rec = {
                    "type": "response",
                    "ts": time.time(),
                    "url": url,
                    "status": status,
                    "contentType": ctype,
                    "derived": derived or None,
                }
                if body_obj is not None:
                    rec["body"] = body_obj
                elif text_snip:
                    rec["textSnippet"] = text_snip
                await log_json(rec)
            except Exception:
                pass

        # register (schedule async tasks from sync event callback)
        page.on("request", lambda r: asyncio.create_task(_on_request(r)))
        page.on("response", lambda r: asyncio.create_task(_on_response(r)))

        print("[intercept] 브라우저 오픈 중 ...")
        await page.goto("https://new.land.naver.com/offices")
        print("""
============================================================
지도 조작 안내:
  1) 로그인 필요 시 직접 로그인 (쿠키도 자동 포함)
  2) 지도 드래그/확대/축소, 원하는 필터 클릭
  3) 숙박/상업 시설 관련 탭/필터를 열어 실제 매물 호출 유도
  4) duration 종료 전까지 자유롭게 탐색
------------------------------------------------------------
종료 조건:
  - 지정된 duration 초 경과 또는 CTRL+C
출력 파일(JSONL):
  - request/response 가 한 줄씩 append 기록
============================================================
""".strip())

        try:
            while True:
                await asyncio.sleep(1)
                if time.time() - started > duration:
                    break
        except KeyboardInterrupt:
            print("\n[intercept] 사용자 중단(Ctrl+C) 감지 → 종료 절차 진행")

        print("[intercept] 종료 중...")
        await context.storage_state(path=str(output.with_suffix(".state.json")))
        await browser.close()
        f.close()
    print(f"[summary] requests={count_req} responses={count_resp} file={output}")


def main():  # pragma: no cover
    ap = argparse.ArgumentParser(description="실시간 브라우저 인터셉트")
    ap.add_argument("--output", default="capture.jsonl")
    ap.add_argument("--duration", type=int, default=180, help="인터셉트 유지 시간(초)")
    ap.add_argument("--headless", action="store_true", help="headless 모드 (권장X)")
    args = ap.parse_args()
    asyncio.run(run(headless=args.headless, output=Path(args.output), duration=args.duration))


if __name__ == "__main__":  # pragma: no cover
    main()
