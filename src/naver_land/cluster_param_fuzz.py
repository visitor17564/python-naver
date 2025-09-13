"""Cluster parameter fuzzing tool.

목적:
  - /api/articles/clusters 호출 시 어떤 파라미터 조합이 실제 데이터(클러스터/마커/매물번호)를 반환하는지 탐색
  - tradeType / realEstateType / showArticle / sameAddressGroup / prefetch_cortars 조합 실험
  - (확장 여지) price/area/rent 필터, tag, priceType 등

사용 예:
  python -m naver_land.cluster_param_fuzz \
    --top-lat 37.60 --bottom-lat 37.50 --left-lon 126.90 --right-lon 127.02 \
    --zoom 14 --real-estate-type GM:SG --trade-type A1 \
    --init-session --output fuzz_results.jsonl --stop-on-hit

출력:
  - JSON Lines (각 조합 1라인) 기본
  - --summary-only 사용 시 표 형태 요약

주의:
  - 조합 수 (기본 2^5 = 32) * 재시도 → 속도 느릴 수 있으니 필요 시 --limit 사용
  - net debug 활성화 (--debug-net) 시 대량 로그 생성 → 짧은 조합 권장
"""
from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path
from typing import List, Dict, Any
from .client import NaverLandClient
from .cluster_fetcher import ClusterArticleExtractor


def build_argparser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Fuzz parameter combinations for /api/articles/clusters")
    p.add_argument("--top-lat", type=float, required=True)
    p.add_argument("--bottom-lat", type=float, required=True)
    p.add_argument("--left-lon", type=float, required=True)
    p.add_argument("--right-lon", type=float, required=True)
    p.add_argument("--zoom", type=int, default=14)
    p.add_argument("--trade-type", dest="trade_type")
    p.add_argument("--real-estate-type", dest="real_estate_type")
    p.add_argument("--init-session", action="store_true")
    p.add_argument("--prefetch-cortars", action="store_true", help="기본 조합에 prefetch 포함도 실험")
    p.add_argument("--output", default="fuzz_results.jsonl")
    p.add_argument("--limit", type=int, help="최대 시도 조합 수")
    p.add_argument("--stop-on-hit", action="store_true", help="비어있지 않은 클러스터/기사 발견 즉시 중단")
    p.add_argument("--debug-net", action="store_true")
    p.add_argument("--summary-only", action="store_true")
    # Fast tuning options
    p.add_argument("--fast", action="store_true", help="지연/재시도 최소화 (429 위험)" )
    p.add_argument("--no-throttle", action="store_true", help="throttle 완전 비활성")
    p.add_argument("--request-delay", type=float, help="기본 rateDelay 강제 설정")
    p.add_argument("--timeout", type=float, help="요청 타임아웃 override")
    p.add_argument("--no-variants", action="store_true", help="/api/articles/clusters 경로 변형 시도 생략 (1회만)")
    p.add_argument("--rate-delay", type=float, help="클라이언트 rateLimiter delay override")
    p.add_argument("--rate-max-delay", type=float, help="클라이언트 rateLimiter maxDelay override")
    p.add_argument("--fast-no-wait", action="store_true", help="rateLimiter/throttle 전부 0 으로 (과도 위험)")
    return p


def cluster_keys(data: Any) -> List[str]:
    if not isinstance(data, dict):
        return []
    return [k for k in data.keys() if any(x in k.lower() for x in ("cluster", "marker", "article"))]


def main():  # pragma: no cover
    ap = build_argparser()
    args = ap.parse_args()

    client = NaverLandClient()
    if args.debug_net:
        client.session.enable_net_debug()
    if args.init_session:
        client.initialize_session()
    # Fast tuning
    if args.request_delay is not None:
        client.session.tune(request_delay=args.request_delay)
    if args.fast:
        client.session.tune(request_delay=0.3, throttle_min=0.02, throttle_max=0.06)
    if args.no_throttle:
        client.session.tune(request_delay=0.0, throttle_min=0.0, throttle_max=0.0, disable_throttle=True)
    if args.timeout is not None:
        client.request_timeout = args.timeout
    if args.rate_delay is not None or args.rate_max_delay is not None:
        client.tune_rate_limiter(delay=args.rate_delay, max_delay=args.rate_max_delay)
    if args.fast_no_wait:
        client.session.tune(request_delay=0.0, throttle_min=0.0, throttle_max=0.0, disable_throttle=True)
        client.tune_rate_limiter(delay=0.0, max_delay=0.5)

    extractor = ClusterArticleExtractor(client)

    # 각 차원의 옵션 (True=포함, False=생략)
    trade_dim = [True, False] if args.trade_type else [False]
    retype_dim = [True, False] if args.real_estate_type else [False]
    show_dim = [True, False]
    same_dim = [True, False]
    prefetch_dim = [True, False] if args.prefetch_cortars else [False]

    combos = list(itertools.product(trade_dim, retype_dim, show_dim, same_dim, prefetch_dim))
    if args.limit is not None:
        combos = combos[: args.limit]

    results: List[Dict[str, Any]] = []
    hit_found = False

    for idx, (use_trade, use_retype, show_art, same_addr, prefetch_flag) in enumerate(combos, 1):
        client.status_log.clear()
        trade_val = args.trade_type if use_trade else None
        retype_val = args.real_estate_type if use_retype else None
        data = client.cluster_articles(
            top_lat=args.top_lat,
            bottom_lat=args.bottom_lat,
            left_lon=args.left_lon,
            right_lon=args.right_lon,
            zoom=args.zoom,
            trade_type=trade_val,
            real_estate_type=retype_val,
            show_article=show_art,
            same_address_group=same_addr,
            prefetch_cortars=prefetch_flag,
            variants=not args.no_variants,
        )
        article_nos = []
        empty_cluster = True
        klist: List[str] = []
        if data:
            klist = cluster_keys(data)
            if klist:
                article_nos = extractor.extract_article_nos(data)
                empty_cluster = len(article_nos) == 0
            else:
                # dict인데 의미있는 키가 없는 경우 emptyCluster 유지
                pass
        status_last = client.status_log[-1] if client.status_log else {}
        rec = {
            "idx": idx,
            "useTrade": use_trade,
            "useRealEstateType": use_retype,
            "showArticle": show_art,
            "sameAddressGroup": same_addr,
            "prefetch": prefetch_flag,
            "statusLast": status_last.get("status"),
            "emptyCluster": empty_cluster,
            "clusterKeys": klist[:8],
            "articleCount": len(article_nos),
            "articleSample": article_nos[:5],
        }
        results.append(rec)
        line = json.dumps(rec, ensure_ascii=False)
        if not args.summary_only:
            with open(args.output, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        if not empty_cluster:
            hit_found = True
            if args.stop_on_hit:
                break

    # 요약 출력
    non_empty = [r for r in results if not r["emptyCluster"]]
    print(f"Total combos tried: {len(results)}; non-empty: {len(non_empty)}")
    if non_empty:
        print("First non-empty combo:")
        print(json.dumps(non_empty[0], ensure_ascii=False, indent=2))

    if args.summary_only:
        # 간단 테이블 풍 요약
        for r in results:
            mark = "*" if not r["emptyCluster"] else "-"
            print(
                f"{mark} idx={r['idx']} trade={r['useTrade']} rtype={r['useRealEstateType']} show={r['showArticle']} same={r['sameAddressGroup']} prefetch={r['prefetch']} status={r['statusLast']} keys={','.join(r['clusterKeys']) or '-'} count={r['articleCount']}"
            )

    if hit_found:
        print("[info] Hit discovered. Consider adopting that combo as default.")
    else:
        print("[info] No non-empty cluster combos in tested set.")


if __name__ == "__main__":  # pragma: no cover
    main()
