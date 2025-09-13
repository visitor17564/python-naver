"""Playwright HAR capture script for Naver Land offices page.

실행 목적:
 1) land/new.land 초기 쿠키 확보
 2) offices 대상 URL 접근
 3) HAR 저장 (엔드포인트 사후 분석)

사용 방법 (로컬):
  python -m naver_land.har_capture --lat 35.5715527 --lon 126.8467118 --zoom 15 \
      --a GM:SG --b A1 --e RETAIL --article 2548432421 --har offices.har

주의:
 - new.land.naver.com/offices 가 404 발생 시, 그래도 HAR에 요청 기록 남을 수 있음
 - 추가 상호작용(스크롤/클릭) 자동화 필요 시 후속 확장
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

try:
    from playwright.async_api import async_playwright
except ImportError as e:  # noqa: BLE001
    raise SystemExit("Playwright not installed. Run: pip install playwright && playwright install") from e


async def capture(args):
    offices_url = (
        f"https://new.land.naver.com/offices?ms={args.lat},{args.lon},{args.zoom}"
        f"&a={args.a}&b={args.b}&e={args.e}&ad=true"
        + (f"&articleNo={args.article}" if args.article else "")
    )

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=not args.headful)
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
            ),
            record_har_path=args.har,
            record_har_content="embed",
        )
        page = await context.new_page()
        await page.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
        )

        # 1. land (쿠키)
        await page.goto("https://land.naver.com/", wait_until="domcontentloaded")
        await page.wait_for_timeout(1200)

        # 2. new.land root
        try:
            await page.goto("https://new.land.naver.com/", wait_until="domcontentloaded")
            await page.wait_for_timeout(1200)
        except Exception:  # noqa: BLE001
            pass

        # 3. offices URL
        await page.goto(offices_url, wait_until="domcontentloaded")
        await page.wait_for_timeout(args.wait)

        # 3-1. Optional interactive map actions to trigger cluster/list API
        if args.interact_map:
            # 기본적으로 몇 번 드래그 & 줌 이벤트를 날려 네트워크 호출을 유도한다.
            # 구체 element selector 를 모르는 상황이라 viewport 좌표 기반으로 수행.
            try:
                for i in range(args.drag_count):
                    await page.mouse.move(800, 400)
                    await page.mouse.down()
                    await page.mouse.move(650, 420, steps=15)
                    await page.mouse.up()
                    await page.wait_for_timeout(600)
                # Zoom in/out via wheel (양수=아래/축소, 음수=위/확대 브라우저마다 다를 수 있음)
                for _ in range(args.zoom_in):
                    await page.mouse.wheel(0, -400)
                    await page.wait_for_timeout(450)
                for _ in range(args.zoom_out):
                    await page.mouse.wheel(0, 400)
                    await page.wait_for_timeout(450)
                # 추가로 JS dispatch (일부 지도 라이브러리가 wheel 이벤트 filtering 할 경우 대비)
                await page.evaluate("window.dispatchEvent(new Event('resize'));")
                await page.wait_for_timeout(800)
            except Exception:  # noqa: BLE001
                pass

        # 4. fallback mobile map if 404
        if "/404" in page.url:
            if args.mobile_fallback:
                await page.goto("https://m.land.naver.com/map", wait_until="domcontentloaded")
                await page.wait_for_timeout(args.wait)

        await context.close()
        await browser.close()
    print(f"HAR saved to {args.har}")


def build_argparser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Capture HAR for Naver Land offices")
    parser.add_argument("--lat", type=float, required=True)
    parser.add_argument("--lon", type=float, required=True)
    parser.add_argument("--zoom", type=int, default=15)
    parser.add_argument("--a", type=str, default="GM:SG")
    parser.add_argument("--b", type=str, default="A1")
    parser.add_argument("--e", type=str, default="RETAIL")
    parser.add_argument("--article", type=str, default=None)
    parser.add_argument("--har", type=Path, default=Path("offices.har"))
    parser.add_argument("--wait", type=int, default=4000, help="ms to wait after navigation")
    parser.add_argument("--headful", action="store_true", help="Show browser UI")
    parser.add_argument("--mobile-fallback", action="store_true", help="Try mobile map if 404")
    parser.add_argument("--interact-map", action="store_true", help="지도 드래그/줌 상호작용 수행")
    parser.add_argument("--drag-count", type=int, default=2, help="드래그 반복 횟수")
    parser.add_argument("--zoom-in", type=int, default=1, help="줌인 시도 횟수 (wheel)")
    parser.add_argument("--zoom-out", type=int, default=0, help="줌아웃 시도 횟수 (wheel)")
    return parser


def main():
    parser = build_argparser()
    args = parser.parse_args()
    asyncio.run(capture(args))


if __name__ == "__main__":  # pragma: no cover
    main()
