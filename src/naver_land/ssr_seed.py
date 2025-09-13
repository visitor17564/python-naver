"""SSR offices 페이지 내 embedded JSON 추출 스크립트.

목표:
 1) /offices?ms=... 진입 시 초기 HTML 안에 포함된 window.__DATA 혹은 유사 구조 탐색
 2) JSON 블록 추출 후 파일 저장하여 seed (cortarNo, 좌표 등) 확보

용법:
  python -m naver_land.ssr_seed --lat 35.57 --lon 126.84 --zoom 15 --a GM:SG --b A1 --e RETAIL --out seed.json

제약:
 - 실제 스크립트 변수명은 변동 가능. 정규식 기반 fallback 여러 개 시도
 - HTML 404/가드 페이지일 경우 빈 결과
"""
from __future__ import annotations

import re
import json
import argparse
from .client import NaverLandClient

PATTERNS = [
    re.compile(r"window\.__DATA\s*=\s*(\{.*?\})\s*;<", re.DOTALL),
    re.compile(r"__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;<", re.DOTALL),
]


def extract_embedded_json(html: str) -> dict | None:
    for pat in PATTERNS:
        m = pat.search(html)
        if not m:
            continue
        blob = m.group(1)
        # 중괄호 밸런스가 깨질 수 있어 단순 보정 시도
        try:
            return json.loads(blob)
        except Exception:  # noqa: BLE001
            # trailing 내용 잘라내기 재시도
            for cut in range(10):
                try:
                    return json.loads(blob[: len(blob) - cut])
                except Exception:
                    pass
    return None


def build_offices_url(lat: float, lon: float, zoom: int, a: str, b: str, e: str) -> str:
    base = "https://new.land.naver.com/offices"
    query = f"ms={lat},{lon},{zoom}&a={a}&b={b}&e={e}&ad=true"
    return f"{base}?{query}"


def main():  # pragma: no cover
    ap = argparse.ArgumentParser(description="Extract embedded JSON from offices SSR HTML")
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--zoom", type=int, default=15)
    ap.add_argument("--a", default="GM:SG")
    ap.add_argument("--b", default="A1")
    ap.add_argument("--e", default="RETAIL")
    ap.add_argument("--out", default="seed.json")
    ap.add_argument("--init-session", action="store_true")
    ap.add_argument("--cookie-state")
    ap.add_argument("--debug-net", action="store_true")
    ap.add_argument("--net-log")
    args = ap.parse_args()

    client = NaverLandClient()
    if args.debug_net:
        client.session.enable_net_debug()
    if args.init_session:
        client.initialize_session()
    if args.cookie_state:
        from .browser_state import load_cookies_from_storage
        try:
            load_cookies_from_storage(args.cookie_state, client.session, override=True)
        except Exception as e:  # noqa: BLE001
            print(f"[warn] cookie state load fail: {e}")

    url = build_offices_url(args.lat, args.lon, args.zoom, args.a, args.b, args.e)
    resp = client.session.request("GET", url, headers={
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Upgrade-Insecure-Requests": "1",
    })
    if resp.status_code != 200:
        print(f"[warn] non-200 ({resp.status_code}) HTML; extraction may fail")
    data = extract_embedded_json(resp.text)
    if not data:
        print("[info] No embedded JSON pattern matched")
        out_obj = {}
    else:
        out_obj = data
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out_obj, f, ensure_ascii=False, indent=2)
    print(f"Seed JSON saved → {args.out} (keys={list(out_obj)[:8]})")
    if args.debug_net and args.net_log:
        client.session.dump_net_log(args.net_log)


if __name__ == "__main__":  # pragma: no cover
    main()
