"""Headful Chromium 기반 /api/articles 수집.

전략:
 1. Playwright chromium(headful) 실행 (stealth 비사용, 자연스러운 navigation)
 2. offices 지도 페이지로 이동하면서 network route 로 /api/articles 요청 가로채어 직접 fetch
 3. cortarNo 순회: 해당 cortar 중심 근처로 ms=lat,lon,zoom 파라미터 붙여 offices 로 이동 → 페이지 내부 JS 가 articles 호출 유도
    - 만약 자동 호출이 없다면 page.evaluate 로 fetch 직접 수행
 4. 응답 JSON 을 JSONL 로 저장 (data/browser_articles.jsonl)
 5. 중간 진행 상황 및 실패 로그 출력

주의:
 - cortarNo -> 위경도 매핑 필요: 현재는 placeholder (향후 행정동 중심좌표 캐시 필요)
 - 임시로 lat/lon 37.5665,126.9780 (서울 시청) 사용 후 cortarNo 만 파라미터로 fetch
 - Invalid referrer 회피: 실제 브라우저 context 내 window.fetch 사용

후속 개선:
 - cortar_cache.json 내 centroid(lat,lon) 사전 계산/주입
 - cluster 기반 bounds 이동 후 자연스러운 스크롤/줌
"""
from __future__ import annotations

import json
import asyncio
import time
import random
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

from playwright.sync_api import sync_playwright

OUTPUT_DIR = Path('data')
BROWSER_ARTICLES = OUTPUT_DIR / 'browser_articles.jsonl'

# 임시: cortar 중심 좌표 미확정 → 공통 좌표 사용 (후속 교체)
DEFAULT_LAT = 37.5665
DEFAULT_LON = 126.9780
DEFAULT_ZOOM = 16

FETCH_SCRIPT = """
window.__NL_FETCH__ = async function(cortarNo, page, extra){
    try {
        let url;
        if (window.__NL_RAW_QUERY__) {
            // raw query template 지원: {cortarNo}, {page} 치환
            url = 'https://new.land.naver.com/api/articles?' + window.__NL_RAW_QUERY__
                .replace(/\{cortarNo\}/g, cortarNo)
                .replace(/\{page\}/g, String(page));
        } else {
            const baseParams = {
                cortarNo: cortarNo,
                page: String(page),
                order: 'rank',
                showArticle: 'true',
                sameAddressGroup: 'true'
            };
            if (extra && typeof extra === 'object') {
                for (const [k,v] of Object.entries(extra)) {
                    if (v !== undefined && v !== null) baseParams[k] = String(v);
                }
            }
            const params = new URLSearchParams(baseParams);
            url = `https://new.land.naver.com/api/articles?${params.toString()}`;
        }
        const resp = await fetch(url, {credentials: 'include'});
        let json = null; let text = null;
        try {
            if (resp.headers.get('content-type')?.includes('application/json')) {
                json = await resp.json();
            } else {
                text = await resp.text();
            }
        } catch(e) { text = text || '(parse-failed)'; }
        return {status: resp.status, ok: resp.ok, json, text, headers: Object.fromEntries(resp.headers.entries())};
    } catch(e){
        return {status: -1, ok:false, error: String(e)};
    }
};
"""


def append_record(obj: dict):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with BROWSER_ARTICLES.open('a', encoding='utf-8') as f:
        f.write(json.dumps(obj, ensure_ascii=False) + '\n')


def _load_centroids(cortar_cache_path: Optional[str]) -> Dict[str, Tuple[float,float]]:
    if not cortar_cache_path:
        return {}
    p = Path(cortar_cache_path)
    if not p.exists():
        print(f"[warn] cortar_cache not found: {cortar_cache_path}")
        return {}
    try:
        data = json.loads(p.read_text(encoding='utf-8'))
    except Exception as e:  # noqa: BLE001
        print(f"[warn] failed to load cortar_cache: {e}")
        return {}
    centroids: Dict[str, Tuple[float,float]] = {}
    for item in data:
        cno = item.get('cortarNo')
        lat = item.get('lat')
        lon = item.get('lon')
        if cno and isinstance(lat,(int,float)) and isinstance(lon,(int,float)):
            centroids[cno] = (lat, lon)
    return centroids


UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.5 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127 Safari/537.36",
]


def _choose_ua(random_ua: bool) -> str:
    if random_ua:
        return random.choice(UA_POOL)
    return UA_POOL[0]


def _human_actions(page, enabled: bool):
    if not enabled:
        return
    try:
        # 랜덤 마우스 움직임 & 약간의 스크롤
        for _ in range(random.randint(2, 4)):
            x = random.randint(50, 900)
            y = random.randint(80, 700)
            page.mouse.move(x, y, steps=random.randint(3, 12))
            if random.random() < 0.3:
                page.mouse.click(x, y, delay=random.randint(10, 120))
        if random.random() < 0.6:
            page.mouse.wheel(0, random.randint(200, 800))
            page.wait_for_timeout(random.randint(200, 500))
    except Exception:
        pass


def collect_browser(
    cortar_list: List[str],
    max_pages: Optional[int],
    delay: float,
    retries: int = 3,
    navigate_each: bool = False,
    extra_query: Optional[Dict[str,str]] = None,
    mode: str = 'fetch',
    passive_wait: float = 4.0,
    debug: bool = False,
    cortar_cache: Optional[str] = None,
    warmup: bool = False,
    save_storage: Optional[str] = None,
    load_storage: Optional[str] = None,
    human: bool = False,
    random_ua: bool = False,
    user_data_dir: Optional[str] = None,
    raw_query: Optional[str] = None,
    detail: bool = False,
    motel_substr: str = '모텔',
    detail_url_template: str = 'https://new.land.naver.com/offices?a=GM&b=A1&e=RETAIL&ad=true&articleNo={articleNo}',
    detail_dir: str = 'data/detail',
):
    centroids = _load_centroids(cortar_cache)
    with sync_playwright() as p:
        launch_args = ["--disable-blink-features=AutomationControlled"]
        if user_data_dir:
            browser = p.chromium.launch_persistent_context(
                user_data_dir,
                headless=False,
                args=launch_args,
                locale='ko-KR',
                user_agent=_choose_ua(random_ua),
                viewport={"width": 1280, "height": 900},
                java_script_enabled=True,
                extra_http_headers={'Accept-Language': 'ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7'},
            )
            ctx = browser  # type: ignore
            page = ctx.new_page()
        else:
            browser = p.chromium.launch(headless=False, args=launch_args)  # headful
            ctx = browser.new_context(
                viewport={"width": 1280, "height": 900},
                java_script_enabled=True,
                user_agent=_choose_ua(random_ua),
                locale='ko-KR',
                extra_http_headers={
                    'Accept-Language': 'ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7',
                },
                storage_state=load_storage if load_storage and Path(load_storage).exists() else None,
            )
            page = ctx.new_page()
        # optional warmup on legacy domain
        if warmup:
            legacy = 'https://land.naver.com/'
            try:
                page.goto(legacy, wait_until='domcontentloaded')
                page.wait_for_timeout(700)
                if debug:
                    print('[debug] warmup legacy cookies:', page.evaluate('document.cookie')[:180])
            except Exception as e:  # noqa: BLE001
                if debug:
                    print('[debug] warmup error:', e)
        # init script (항상 페이지 로드 전에 주입)
        if raw_query:
            ctx.add_init_script(f"window.__NL_RAW_QUERY__ = {json.dumps(raw_query)};")
        ctx.add_init_script(FETCH_SCRIPT)
        def _fallback_nav():
            seq = [
                "https://new.land.naver.com/",
                "https://new.land.naver.com/offices",
                "https://new.land.naver.com/houses",
                "https://new.land.naver.com/complexes",
            ]
            for u in seq:
                try:
                    page.goto(u, wait_until='domcontentloaded')
                    page.wait_for_timeout(600)
                    if '404' not in (page.title() or '').lower():
                        return True
                except Exception:
                    pass
            return False

        page.goto("https://new.land.naver.com/offices?ms=%f,%f,%d" % (DEFAULT_LAT, DEFAULT_LON, DEFAULT_ZOOM))
        page.wait_for_load_state('domcontentloaded')
        page.wait_for_timeout(800)
        if '404' in (page.title() or '').lower():
            if debug:
                print('[debug] initial 404 -> fallback sequence')
            ok = _fallback_nav()
            if not ok and debug:
                print('[debug] fallback unsuccessful; proceed anyway')
        _human_actions(page, human)
        # 보조: 혹시 기존 페이지에서 override 되었을 경우 재정의 시도
        page.evaluate("(() => { if (typeof window.__NL_FETCH__ !== 'function') { %s } })();" % FETCH_SCRIPT.replace('\n',' '))

        if debug:
            try:
                cookie_str = page.evaluate("document.cookie")
                print(f"[debug] initial cookies: {cookie_str[:200]}")
            except Exception:
                pass

        passive_buffer: list[dict] = []
        if mode == 'passive':
            def _on_response(resp):
                try:
                    url = resp.url
                    if '/api/articles' in url:
                        status = resp.status
                        rec: dict[str, Any] = { 'url': url, 'status': status }
                        if status == 200:
                            try:
                                body = resp.json()
                            except Exception:
                                try:
                                    t = resp.text()
                                    body = {'_text_snippet': t[:400]}
                                except Exception:
                                    body = {'_error': 'body-read-failed'}
                            rec['data'] = {
                                'count': len(body.get('articleList', [])) if isinstance(body, dict) else None,
                                'isMoreData': body.get('isMoreData') if isinstance(body, dict) else None,
                            }
                        passive_buffer.append(rec)
                except Exception:
                    pass
            page.on('response', _on_response)

        for idx, cortar_no in enumerate(cortar_list):
            print(f"[browser-collect] cortar={cortar_no} ({idx+1}/{len(cortar_list)})")
            page.evaluate("window.lastArticles = []")
            page.wait_for_timeout(200)

            if navigate_each:
                if cortar_no in centroids:
                    lat, lon = centroids[cortar_no]
                else:
                    lat, lon = DEFAULT_LAT, DEFAULT_LON
                region_url = (
                    f"https://new.land.naver.com/offices?cortarNo={cortar_no}&ms={lat:.4f},{lon:.4f},{DEFAULT_ZOOM}"
                )
                page.goto(region_url, wait_until='domcontentloaded')
                page.wait_for_timeout(500)
                _human_actions(page, human)
                if debug:
                    print(f"[debug] navigated URL: {page.url}")
                    try:
                        print("[debug] cookies(after nav):", page.evaluate("document.cookie")[:200])
                    except Exception:
                        pass

            if mode == 'passive':
                page.wait_for_timeout(int(passive_wait * 1000))
                passive_copy = passive_buffer.copy()
                passive_buffer.clear()
                if not passive_copy:
                    append_record({
                        'cortarNo': cortar_no,
                        'mode': 'passive',
                        'status': 'no-capture'
                    })
                else:
                    for rec in passive_copy:
                        append_record({
                            'cortarNo': cortar_no,
                            'mode': 'passive',
                            **rec
                        })
                continue
            # 페이지 fetch 반복
            page_num = 1
            while True:
                attempt = 0
                while True:
                    attempt += 1
                    try:
                        # sync playwright: page.evaluate("(c,p)=>...", arg) 는 단일 arg 전달
                        # 여러 인자 전달 위해 dict 포장
                        result = page.evaluate(
                            "(args) => window.__NL_FETCH__(args.cortarNo, args.page, args.extra)",
                            {"cortarNo": cortar_no, "page": page_num, 'extra': extra_query or {}}
                        )
                        if result is None:
                            raise RuntimeError("fetch returned None (script not injected?)")
                        break
                    except Exception as e:  # noqa: BLE001
                        if attempt >= retries:
                            append_record({
                                'cortarNo': cortar_no,
                                'page': page_num,
                                'status': 'eval-exception',
                                'error': str(e)[:300],
                            })
                            result = {'status': -1, 'ok': False}
                            break
                        # exponential-ish backoff + jitter
                        sleep_s = (0.5 * attempt) + random.uniform(0, 0.3)
                        time.sleep(sleep_s)
                status = result.get('status')
                if status != 200:
                    snippet = None
                    if result.get('text'):
                        snippet = (result.get('text') or '')[:300]
                    append_record({
                        'cortarNo': cortar_no,
                        'page': page_num,
                        'status': status,
                        'reason': 'non-200',
                        'error': result.get('error'),
                        'body': snippet,
                    })
                    if debug:
                        print(f"[debug] non-200 status={status} snippet={snippet!r}")
                    break
                data = result.get('json') or {}
                articles = data.get('articleList', [])
                append_record({
                    'cortarNo': cortar_no,
                    'page': page_num,
                    'status': status,
                    'count': len(articles),
                    'isMoreData': data.get('isMoreData'),
                    'articleNos': [a.get('articleNo') for a in articles if a.get('articleNo')],
                })
                print(f"  page={page_num} count={len(articles)} more={data.get('isMoreData')}")

                # 모텔 문자열 포함 상세 수집
                if detail and articles:
                    matches = []
                    for a in articles:
                        text_parts = []
                        for k in ('articleName','articleTypeName','realEstateTypeName','tradeTypeName','buildingName','sectionName','tagList'):
                            v = a.get(k)
                            if isinstance(v,str):
                                text_parts.append(v)
                            elif isinstance(v, list):
                                text_parts.extend([str(x) for x in v if isinstance(x,(str,int,float))])
                        if motel_substr in ' '.join(text_parts):
                            matches.append(a)
                    if matches and debug:
                        print(f"    [detail] motel match {len(matches)} articles")
                    if matches:
                        Path(detail_dir).mkdir(parents=True, exist_ok=True)
                        for ma in matches:
                            art_no = ma.get('articleNo')
                            if not art_no:
                                continue
                            durl = detail_url_template.format(articleNo=art_no)
                            try:
                                dpage = ctx.new_page()
                                dpage.goto(durl, wait_until='domcontentloaded')
                                dpage.wait_for_timeout(random.randint(500,1000))
                                # SSR JSON 시도
                                payload = None
                                try:
                                    payload = dpage.evaluate("() => { const s=document.querySelector('script#__NEXT_DATA__'); if(s){try{return JSON.parse(s.textContent);}catch(e){}} return {title: document.title, html: document.documentElement.innerHTML.slice(0,3500)}; }")
                                except Exception:
                                    payload = {'title': dpage.title(), 'html': dpage.content()[:3500]}
                                out = {
                                    'cortarNo': cortar_no,
                                    'articleNo': art_no,
                                    'detailUrl': durl,
                                    'capturedAt': int(time.time()),
                                    'payload': payload,
                                }
                                out_path = Path(detail_dir)/f"detail_{art_no}.json"
                                out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
                                append_record({'cortarNo': cortar_no,'page': page_num,'detailCollected': art_no})
                                if debug:
                                    print(f"      [detail] saved {art_no}")
                            except Exception as de:  # noqa: BLE001
                                append_record({'cortarNo': cortar_no,'page': page_num,'detailError': str(de)[:160],'articleNo': art_no})
                            finally:
                                try:
                                    dpage.close()
                                except Exception:
                                    pass
                if not data.get('isMoreData'):
                    break
                page_num += 1
                if max_pages and page_num > max_pages:
                    break
                try:
                    # delay + 소량 랜덤
                    jitter = random.uniform(0, delay * 0.3)
                    page.wait_for_timeout(int((delay + jitter) * 1000))
                    _human_actions(page, human)
                except KeyboardInterrupt:
                    print("\n[interrupt] 사용자 중단")
                    try:
                        browser.close()
                    except Exception:
                        pass
                    return
        # 저장
        if save_storage:
            try:
                state = ctx.storage_state()  # type: ignore
                Path(save_storage).parent.mkdir(parents=True, exist_ok=True)
                Path(save_storage).write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
                if debug:
                    print(f"[debug] storage state saved -> {save_storage}")
            except Exception as e:  # noqa: BLE001
                if debug:
                    print('[debug] save storage failed:', e)
        browser.close()


def main():
    import argparse
    ap = argparse.ArgumentParser(description='Headful Chromium 기반 /api/articles 수집 (fetch)')
    ap.add_argument('--cortar-list', help='콤마 구분 cortarNo 목록 (테스트용)', default='1111010100')
    ap.add_argument('--max-pages', type=int, default=None)
    ap.add_argument('--delay', type=float, default=1.2, help='페이지 간 대기 (초)')
    ap.add_argument('--retries', type=int, default=3, help='evaluate fetch 재시도 횟수')
    ap.add_argument('--navigate-each', action='store_true', help='각 cortarNo 별 referer URL navigation')
    ap.add_argument('--extra-query', default='', help='추가 쿼리 (key=value&...)')
    ap.add_argument('--mode', choices=['fetch','passive'], default='fetch', help='passive: 자연 발생 네트워크 캡쳐')
    ap.add_argument('--passive-wait', type=float, default=4.0, help='passive 모드 대기 시간(초)')
    ap.add_argument('--debug', action='store_true', help='디버그 정보 출력')
    ap.add_argument('--cortar-cache', default='', help='cortar_cache.json 경로 (centroid 지도 이동)')
    ap.add_argument('--warmup', action='store_true', help='land.naver.com 선 방문 후 new.land 진입')
    ap.add_argument('--save-storage', default='', help='세션 storage state 저장 경로(json)')
    ap.add_argument('--load-storage', default='', help='세션 storage state 로드 경로(json)')
    ap.add_argument('--human', action='store_true', help='인간 행동(마우스 이동/스크롤) 시뮬')
    ap.add_argument('--random-ua', action='store_true', help='User-Agent 풀에서 랜덤 선택')
    ap.add_argument('--user-data-dir', default='', help='persistent context 사용자 데이터 디렉토리')
    ap.add_argument('--raw-query', default='', help='전체 쿼리 템플릿 (예: cortarNo={cortarNo}&page={page}&order=rank&... )')
    ap.add_argument('--detail', action='store_true', help='모텔 문자열 포함 매물 상세 페이지 수집')
    ap.add_argument('--motel-substr', default='모텔', help='상세 수집 트리거 문자열')
    ap.add_argument('--detail-url-template', default='https://new.land.naver.com/offices?a=GM&b=A1&e=RETAIL&ad=true&articleNo={articleNo}', help='상세 페이지 URL 템플릿')
    ap.add_argument('--detail-dir', default='data/detail', help='상세 JSON 저장 디렉토리')
    args = ap.parse_args()
    cortar_list = [c.strip() for c in args.cortar_list.split(',') if c.strip()]
    extra_query: Dict[str,str] | None = None
    if args.extra_query:
        extra_query = {}
        for pair in args.extra_query.split('&'):
            if not pair:
                continue
            if '=' in pair:
                k,v = pair.split('=',1)
                extra_query[k]=v
            else:
                extra_query[pair]=''

    collect_browser(
        cortar_list,
        args.max_pages,
        args.delay,
        retries=args.retries,
        navigate_each=args.navigate_each,
        extra_query=extra_query,
        mode=args.mode,
        passive_wait=args.passive_wait,
        debug=args.debug,
        cortar_cache=args.cortar_cache or None,
        warmup=args.warmup,
        save_storage=args.save_storage or None,
        load_storage=args.load_storage or None,
        human=args.human,
        random_ua=args.random_ua,
        user_data_dir=args.user_data_dir or None,
        raw_query=args.raw_query or None,
        detail=args.detail,
        motel_substr=args.motel_substr,
        detail_url_template=args.detail_url_template,
        detail_dir=args.detail_dir,
    )
    print('[browser-collect] done')

if __name__ == '__main__':  # pragma: no cover
    main()
