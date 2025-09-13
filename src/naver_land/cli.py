"""Command line entry points (초기 버전)."""
from __future__ import annotations

import argparse
from pathlib import Path
from .client import NaverLandClient
from .browser_state import load_cookies_from_storage
from .cluster_fetcher import ClusterArticleExtractor
import os
from .fetcher import OfficeListFetcher, DetailFetcher
from .storage import JSONLWriter


def cmd_offices(args):
    client = NaverLandClient()
    if getattr(args, "debug_net", False):
        client.debug_net = True
        client.session.enable_net_debug()
    # external cookie state 주입 (Playwright storageState) --cookie-state
    if getattr(args, "cookie_state", None):
        path = args.cookie_state
        if not os.path.exists(path):
            print(f"[warn] cookie state file not found: {path}")
        else:
            try:
                n = load_cookies_from_storage(path, client.session, override=True)
                print(f"[cookie] loaded {n} cookies from {path}")
                # 쿠키 상태 있으면 기본적으로 속도 조금 올림 (과도 백오프 방지)
                client.session.tune(request_delay=0.3, throttle_min=0.05, throttle_max=0.12)
            except Exception as e:  # noqa: BLE001
                print(f"[warn] failed loading cookie state: {e}")
    # fast 모드 튜닝: 지연 단축 (실패/429 증가 위험)
    if getattr(args, "fast", False):
        client.session.tune(request_delay=0.4, max_request_delay=4.0, throttle_min=0.05, throttle_max=0.15)
    if getattr(args, "no_throttle", False):
        client.session.tune(request_delay=0.0, throttle_min=0.0, throttle_max=0.0, disable_throttle=True)
    # quick-fail / timeout / retries 옵션 반영
    if getattr(args, "quick_fail", False):
        client.quick_fail = True
    if getattr(args, "timeout", None):
        client.request_timeout = args.timeout
    if getattr(args, "retries", None):
        client.max_retries = args.retries
    # 명시적 세션 초기화 옵션
    if getattr(args, "init_session", False):
        client.initialize_session()
    # 선택적 warm-up: offices 페이지 직접 진입 (쿠키/토큰 안정화 목적)
    if args.warm_lat and args.warm_lon:
        try:
            client.raw_office_page(
                lat=args.warm_lat,
                lon=args.warm_lon,
                zoom=args.warm_zoom,
                a=args.real_estate_type or "GM:SG",
                b=args.trade_type or "A1",
                e="RETAIL",
            )
        except Exception:
            pass

    fetcher = OfficeListFetcher(
        client,
        cortar_no=args.cortar_no,
        trade_type=args.trade_type,
        real_estate_type=args.real_estate_type,
        max_pages=args.max_pages,
    )
    writer = JSONLWriter(Path(args.output))
    count = 0
    print("[info] start fetching pages...")
    for art in fetcher.iter_all(max_pages=args.max_pages, progress=getattr(args, "progress", False)):
        writer.write_articles([art])
        count += 1
        if count >= args.limit:
            break
    print(f"Done. wrote {count} articles (page<= {args.max_pages}) to {args.output}")
    if getattr(args, "debug_net", False) and getattr(args, "net_log", None):
        client.session.dump_net_log(args.net_log)
        print(f"[net] network log saved → {args.net_log}")


def cmd_clusters(args):
    client = NaverLandClient()
    if getattr(args, "debug_net", False):
        client.debug_net = True
        client.session.enable_net_debug()
    if getattr(args, "init_session", False):
        client.initialize_session()
    data = client.cluster_articles(
        top_lat=args.top_lat,
        bottom_lat=args.bottom_lat,
        left_lon=args.left_lon,
        right_lon=args.right_lon,
        zoom=args.zoom,
        trade_type=args.trade_type,
        real_estate_type=args.real_estate_type,
        prefetch_cortars=getattr(args, "prefetch_cortars", False),
    ) or {}
    from pathlib import Path
    import json
    out = Path(args.output)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Cluster JSON saved -> {out}")
    if getattr(args, "debug_net", False) and getattr(args, "net_log", None):
        client.session.dump_net_log(args.net_log)
        print(f"[net] network log saved → {args.net_log}")


def cmd_detail(args):
    client = NaverLandClient()
    if getattr(args, "init_session", False):
        client.initialize_session()
    df = DetailFetcher(client)
    detail = df.fetch_detail(args.article_no)
    writer = JSONLWriter(Path(args.output))
    writer.write_detail(detail)
    print(f"Wrote detail for {args.article_no} -> {args.output}")


def cmd_cluster_extract(args):
    client = NaverLandClient()
    if getattr(args, "debug_net", False):
        client.debug_net = True
        client.session.enable_net_debug()
    # optional cookie state
    if getattr(args, "cookie_state", None):
        import os
        if os.path.exists(args.cookie_state):
            try:
                from .browser_state import load_cookies_from_storage
                n = load_cookies_from_storage(args.cookie_state, client.session, override=True)
                print(f"[cookie] loaded {n} cookies from {args.cookie_state}")
            except Exception as e:  # noqa: BLE001
                print(f"[warn] cookie load failed: {e}")
        else:
            print(f"[warn] cookie state file not found: {args.cookie_state}")
    if getattr(args, "init_session", False):
        client.initialize_session()
    extractor = ClusterArticleExtractor(client)
    result = extractor.fetch_and_extract(
        top_lat=args.top_lat,
        bottom_lat=args.bottom_lat,
        left_lon=args.left_lon,
        right_lon=args.right_lon,
        zoom=args.zoom,
        trade_type=args.trade_type,
        real_estate_type=args.real_estate_type,
        cortar_no=args.cortar_no,
        prefetch_cortars=getattr(args, "prefetch_cortars", False),
    )
    import json
    out = Path(args.output)
    status_log = getattr(client, "status_log", [])
    out.write_text(
        json.dumps(
            {
                "articleNos": result.article_nos,
                "rawKeys": list(result.raw.keys()) if isinstance(result.raw, dict) else None,
                "statusLog": status_log,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    if getattr(args, "dump_raw", None):
        raw_path = Path(args.dump_raw)
        try:
            raw_path.write_text(json.dumps(result.raw, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[debug] raw cluster JSON saved → {raw_path}")
        except Exception as e:  # noqa: BLE001
            print(f"[warn] failed writing raw dump: {e}")
    print(f"cluster-extract: {len(result.article_nos)} articleNos saved → {out}")
    if getattr(args, "debug_net", False) and getattr(args, "net_log", None):
        client.session.dump_net_log(args.net_log)
        print(f"[net] network log saved → {args.net_log}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="naver_land")
    sub = p.add_subparsers(dest="cmd", required=True)

    po = sub.add_parser("offices", help="/api/articles 기반 offices(추정) 목록 수집")
    po.add_argument("--cortar-no", required=True, dest="cortar_no", help="법정동 코드 (cortarNo)")
    po.add_argument("--trade-type", dest="trade_type", help="A1,B1,B2 등 tradeType 코드")
    po.add_argument("--real-estate-type", dest="real_estate_type", help="GM:SG 등 realEstateType 코드")
    po.add_argument("--output", default="offices.jsonl")
    po.add_argument("--warm-lat", type=float, help="사전 warm-up offices 호출용 위도")
    po.add_argument("--warm-lon", type=float, help="사전 warm-up offices 호출용 경도")
    po.add_argument("--warm-zoom", type=int, default=15, help="사전 warm-up 줌")
    po.add_argument("--max-pages", type=int, default=3)
    po.add_argument("--limit", type=int, default=200)
    po.add_argument("--debug", action="store_true", help="향후 디버그용 (미사용 placeholder)")
    po.add_argument("--fast", action="store_true", help="지연 최소화 (429 위험)" )
    po.add_argument("--progress", action="store_true", help="페이지/수집 진행상황 출력")
    po.add_argument("--init-session", action="store_true", help="legacy/new 도메인 방문 통한 쿠키 bootstrap 수행")
    po.add_argument("--cookie-state", dest="cookie_state", help="Playwright export state.json 경로")
    po.add_argument("--no-throttle", action="store_true", help="rateDelay/throttle 비활성 (실험적, 차단 위험)")
    po.add_argument("--quick-fail", action="store_true", help="404/403 즉시 중단")
    po.add_argument("--timeout", type=float, default=None, help="요청 타임아웃 (초)")
    po.add_argument("--retries", type=int, default=None, help="최대 재시도 횟수 (referer candidate 당)")
    po.add_argument("--debug-net", action="store_true", help="요청 네트워크 로그 수집")
    po.add_argument("--net-log", help="네트워크 로그 저장 경로 (newline-delimited JSON)")
    po.set_defaults(func=cmd_offices)

    pc = sub.add_parser("clusters", help="/api/articles/clusters 호출 (bounds 진단)")
    pc.add_argument("--top-lat", type=float, required=True)
    pc.add_argument("--bottom-lat", type=float, required=True)
    pc.add_argument("--left-lon", type=float, required=True)
    pc.add_argument("--right-lon", type=float, required=True)
    pc.add_argument("--zoom", type=int, default=15)
    pc.add_argument("--trade-type", dest="trade_type")
    pc.add_argument("--real-estate-type", dest="real_estate_type")
    pc.add_argument("--output", default="clusters.json")
    pc.add_argument("--init-session", action="store_true")
    pc.add_argument("--prefetch-cortars", action="store_true", help="cluster 호출 전 /api/cortars 워밍업")
    pc.add_argument("--debug-net", action="store_true")
    pc.add_argument("--net-log")
    pc.set_defaults(func=cmd_clusters)

    pd = sub.add_parser("detail", help="(placeholder) article 상세 수집")
    pd.add_argument("article_no", help="매물 번호")
    pd.add_argument("--output", default="detail.jsonl")
    pd.add_argument("--init-session", action="store_true")
    pd.set_defaults(func=cmd_detail)

    # cluster-extract: bounds 기반 클러스터 호출 후 articleNo 추출
    pcx = sub.add_parser("cluster-extract", help="/api/articles/clusters → articleNo 추출")
    pcx.add_argument("--top-lat", type=float, required=True)
    pcx.add_argument("--bottom-lat", type=float, required=True)
    pcx.add_argument("--left-lon", type=float, required=True)
    pcx.add_argument("--right-lon", type=float, required=True)
    pcx.add_argument("--zoom", type=int, default=15)
    pcx.add_argument("--trade-type")
    pcx.add_argument("--real-estate-type")
    # cortar-no 제거 (추측 기반 파라미터 정리)
    pcx.add_argument("--cookie-state")
    pcx.add_argument("--output", default="cluster_extract.json")
    pcx.add_argument("--dump-raw", dest="dump_raw", help="raw cluster JSON 별도 저장 경로")
    pcx.add_argument("--init-session", action="store_true")
    pcx.add_argument("--prefetch-cortars", action="store_true")
    pcx.add_argument("--debug-net", action="store_true")
    pcx.add_argument("--net-log")
    pcx.set_defaults(func=cmd_cluster_extract)

    return p


def main():  # pragma: no cover
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":  # pragma: no cover
    main()
