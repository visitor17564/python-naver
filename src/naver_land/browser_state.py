"""Playwright browser state (쿠키/스토리지) export & requests 세션 주입 헬퍼.

사용 흐름:
 1) python -m naver_land.export_state --headful --out state.json
 2) Python 코드에서 load_cookies_from_storage(state.json, land_session)

주의: Naver 도메인 쿠키 중 보안/httponly 속성은 Playwright storageState 에 포함되지만
      일부 환경에서 path/domain 구문이 맞지 않으면 drop 될 수 있음.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any


async def export_state(args):
    try:
        from playwright.async_api import async_playwright  # type: ignore
    except ImportError as e:  # noqa: BLE001
        raise SystemExit("Playwright not installed. Run: pip install playwright && playwright install") from e

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=not args.headful)
        context = await browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
            ),
        )
        page = await context.new_page()
        await page.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined});")
        # land -> new 순서 방문 (쿠키 세트 확보)
        for u in ["https://land.naver.com/", "https://new.land.naver.com/"]:
            try:
                await page.goto(u, wait_until="domcontentloaded")
                await page.wait_for_timeout(1200)
            except Exception:  # noqa: BLE001
                pass
        state = await context.storage_state()
        args.out.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        await context.close()
        await browser.close()
    print(f"Storage state saved -> {args.out}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Export Playwright storageState (Naver Land)")
    p.add_argument("--out", type=Path, default=Path("state.json"))
    p.add_argument("--headful", action="store_true")
    return p


def main():  # pragma: no cover
    parser = build_parser()
    args = parser.parse_args()
    asyncio.run(export_state(args))


def load_cookies_from_storage(path: str | Path, land_session: Any, *, override: bool = False):
    """Playwright storageState JSON에서 쿠키를 추출해 LandSession.requests.Session 에 삽입.

    Parameters
    ----------
    path : str | Path
        storageState json 경로
    land_session : LandSession
        우리의 LandSession 인스턴스
    override : bool
        True 이면 기존 쿠키 비우고 덮어씀
    """
    if isinstance(path, str):
        path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    cookies = data.get("cookies") or []
    jar = land_session.session.cookies  # requests.cookies.RequestsCookieJar
    if override:
        jar.clear()
    count = 0
    for c in cookies:
        domain = c.get("domain")
        name = c.get("name")
        value = c.get("value")
        if not (domain and name):
            continue
        # Playwright state 는 domain 앞에 . 이 붙는 경우 있음 → 호환 처리
        if domain.startswith('.'):
            domain_use = domain.lstrip('.')
        else:
            domain_use = domain
        jar.set(name, value, domain=domain_use, path=c.get("path") or "/")
        count += 1
    return count


__all__ = ["load_cookies_from_storage"]

if __name__ == "__main__":  # pragma: no cover
    main()
