"""사용자 수동 조작(지도 이동/필터 선택) 중 발생하는 /api/articles 응답 실시간 캡처.

용도:
 1. 자동화 전에 실제 사람이 어떤 URL(쿼리스트링) 조합을 발생시키는지 관찰
 2. referer / 필터 / 카테고리 조합 확인
 3. 성공 200 응답에서 query 파라미터 골라 browser_collect --extra-query 로 재현

특징:
 - Playwright headful Chromium
 - 사용자가 직접 브라우저에서 광주 동구 학동 등 원하는 위치로 이동
 - /api/articles 응답 발생 시 headers + url + 일부 body 메타 추출
 - JSONL 누적 기록 (기본: data/interactive_articles.jsonl)
 - Ctrl+C 로 종료

추가 예정(필요시): storage state 저장/재사용, 특정 DOM 자동 클릭
"""
from __future__ import annotations

import json
import signal
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright, Page
STEALTH_SCRIPT = """
// 최소한의 automation 흔적 제거
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
try { window.chrome = window.chrome || { runtime: {} }; } catch(e) {}
try { Object.defineProperty(navigator, 'plugins', { get: () => [1,2,3] }); } catch(e) {}
try { Object.defineProperty(navigator, 'languages', { get: () => ['ko-KR','ko','en'] }); } catch(e) {}
"""


OUTPUT_DIR = Path('data')
OUT_FILE = OUTPUT_DIR / 'interactive_articles.jsonl'


def append(obj: dict[str, Any]):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with OUT_FILE.open('a', encoding='utf-8') as f:
        f.write(json.dumps(obj, ensure_ascii=False) + '\n')


def _fallback_navigation(page: Page, debug: bool):
    """404 등 비정상 진입 시 기본 경로들 순차 재시도."""
    candidates = [
        'https://new.land.naver.com/',
        'https://new.land.naver.com/offices',
        'https://new.land.naver.com/houses',
        'https://new.land.naver.com/complexes'
    ]
    for url in candidates:
        try:
            page.goto(url, wait_until='domcontentloaded')
            page.wait_for_timeout(600)
            if '404' not in (page.title() or '').lower():
                if debug:
                    print(f"[interactive][fallback] success: {url}")
                return True
        except Exception as e:  # noqa: BLE001
            if debug:
                print('[interactive][fallback] error', url, e)
    return False


def run_interactive(start_url: str, debug: bool = False, warmup: bool = False, stealth: bool = False):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        ctx = browser.new_context(
            viewport={"width": 1400, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/128 Safari/537.36"
            ),
            locale='ko-KR',
            extra_http_headers={
                'Accept-Language': 'ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7',
            },
        )
        if stealth:
            ctx.add_init_script(STEALTH_SCRIPT)
        page = ctx.new_page()

        if warmup:
            # legacy 도메인 먼저 방문 (쿠키/리다이렉션 세션 플래그 획득용)
            legacy = 'https://land.naver.com/'
            print(f"[interactive] warmup visit: {legacy}")
            page.goto(legacy, wait_until='domcontentloaded')
            page.wait_for_timeout(800)
            try:
                print('[interactive][debug] legacy cookies snippet:', page.evaluate('document.cookie')[:180])
            except Exception:
                pass
        print(f"[interactive] open: {start_url}")
        page.goto(start_url, wait_until='domcontentloaded')
        page.wait_for_timeout(700)
        if '404' in (page.title() or '').lower():
            print('[interactive] initial 404 detected -> fallback navigation')
            ok = _fallback_navigation(page, debug)
            if not ok:
                print('[interactive] fallback failed. 수동으로 주소창에 new.land.naver.com 입력 후 조작 시도 가능')

        def on_response(resp):  # noqa: D401
            try:
                url = resp.url
                if '/api/articles?' not in url:
                    return
                status = resp.status
                headers = {k.lower(): v for k, v in resp.headers.items()}
                body_meta: dict[str, Any] = {}
                if status == 200:
                    try:
                        data = resp.json()
                        body_meta['count'] = len(data.get('articleList', [])) if isinstance(data, dict) else None
                        body_meta['isMoreData'] = data.get('isMoreData') if isinstance(data, dict) else None
                        body_meta['articleNosSample'] = [a.get('articleNo') for a in (data.get('articleList') or [])[:5]]
                    except Exception:
                        try:
                            t = resp.text()[:400]
                            body_meta['_text_snippet'] = t
                        except Exception:
                            body_meta['_error'] = 'body-read-failed'
                else:
                    try:
                        t = resp.text()[:300]
                        if t:
                            body_meta['errorSnippet'] = t
                    except Exception:
                        pass
                append({
                    'url': url,
                    'status': status,
                    'headers': headers,
                    **body_meta,
                })
                print(f"[capture] status={status} {url}")
            except Exception:
                pass

        page.on('response', on_response)

        print("[interactive] 이제 브라우저에서 직접: 지도 이동 / 필터 선택 / 줌 / 목록 클릭. 종료: Ctrl+C")
        try:
            while True:
                try:
                    page.wait_for_timeout(1000)
                except Exception as e:  # noqa: BLE001
                    name = type(e).__name__.lower()
                    if 'targetclosed' in name or 'pageclosed' in name:
                        print("[interactive] page closed by user.")
                        break
                    raise
        except KeyboardInterrupt:
            print("\n[interactive] 사용자 Ctrl+C")
        finally:
            try:
                browser.close()
            except Exception:
                pass
            print(f"[interactive] 기록 파일: {OUT_FILE}")


def main():
    import argparse
    ap = argparse.ArgumentParser(description='수동 지도 조작 중 /api/articles 응답 캡처')
    ap.add_argument('--start-url', default='https://new.land.naver.com/offices', help='초기 진입 URL (카테고리 탭)')
    ap.add_argument('--debug', action='store_true')
    ap.add_argument('--warmup', action='store_true', help='land.naver.com 경유 후 start-url 로 이동')
    ap.add_argument('--stealth', action='store_true', help='navigator.webdriver 등 제거 스크립트 주입')
    args = ap.parse_args()
    run_interactive(args.start_url, debug=args.debug, warmup=bool(args.warmup), stealth=bool(args.stealth))


if __name__ == '__main__':  # pragma: no cover
    main()
