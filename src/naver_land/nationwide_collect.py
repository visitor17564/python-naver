"""전국 수집 오케스트레이터 (스켈레톤).

기능:
 1) cortar_cache.json 읽기 (level=3 기준 동 목록)
 2) checkpoint 로드 (재시작 지원)
 3) 각 cortarNo 에 대해 /api/articles page loop
 4) articleNo dedupe (간단 set) + 주기적 flush
 5) raw page 결과 JSONL append

주의: 상세(article detail) 수집은 별도 단계.
"""
from __future__ import annotations

import json
import time
import argparse
from pathlib import Path
from typing import Any, Dict, List, Set, Optional

from .client import NaverLandClient


CHECKPOINT_FILE = Path('state/nationwide_checkpoint.json')
ARTICLE_OUT_DIR = Path('data')
ARTICLE_LINES = ARTICLE_OUT_DIR / 'articles_pages.jsonl'
UNIQUE_IDS_FILE = ARTICLE_OUT_DIR / 'unique_article_ids.txt'
STATS_FILE = ARTICLE_OUT_DIR / 'stats.json'


def load_checkpoint():
    if CHECKPOINT_FILE.exists():
        try:
            return json.loads(CHECKPOINT_FILE.read_text(encoding='utf-8'))
        except Exception:  # noqa: BLE001
            return {}
    return {}


def save_checkpoint(data: dict):
    CHECKPOINT_FILE.parent.mkdir(parents=True, exist_ok=True)
    CHECKPOINT_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def append_article_page(record: dict):
    ARTICLE_OUT_DIR.mkdir(parents=True, exist_ok=True)
    with ARTICLE_LINES.open('a', encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False) + '\n')


def flush_unique_ids(ids: Set[str]):
    if not ids:
        return
    ARTICLE_OUT_DIR.mkdir(parents=True, exist_ok=True)
    existing: Set[str] = set()
    if UNIQUE_IDS_FILE.exists():
        try:
            existing = set(UNIQUE_IDS_FILE.read_text(encoding='utf-8').splitlines())
        except Exception:  # noqa: BLE001
            existing = set()
    merged = sorted(existing.union(ids))
    UNIQUE_IDS_FILE.write_text('\n'.join(merged), encoding='utf-8')


def load_cortar_cache(path: Path) -> List[dict]:
    return json.loads(path.read_text(encoding='utf-8'))


def load_stats() -> dict:
    if STATS_FILE.exists():
        try:
            return json.loads(STATS_FILE.read_text(encoding='utf-8'))
        except Exception:  # noqa: BLE001
            return {}
    return {}


def save_stats(s: dict):
    STATS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding='utf-8')


def safe_sleep(total: float):
    """Interrupt-friendly sleep: 0.1s 단위로 쪼개어 KeyboardInterrupt 반응 빠르게."""
    end = time.time() + total
    while True:
        remaining = end - time.time()
        if remaining <= 0:
            break
        chunk = 0.1 if remaining > 0.1 else remaining
        time.sleep(chunk)


def collect_for_cortar(client: NaverLandClient, cortar_no: str, *, max_pages: Optional[int], sleep_base: float, article_ids: Set[str], verbose: bool=False) -> dict:
    page = 1
    total_pages = 0
    total_articles = 0
    while True:
        try:
            data = client.list_articles(cortar_no=cortar_no, page=page)
        except KeyboardInterrupt:  # 상위로 이유 전달
            return {
                'cortarNo': cortar_no,
                'stoppedPage': page,
                'reason': 'interrupted'
            }
        if not isinstance(data, dict) or 'articleList' not in data:
            # 실패: retry 여지? 여기선 최대 2회 간단 재시도
            retry_ok = False
            for _ in range(2):
                safe_sleep(sleep_base)
                try:
                    data = client.list_articles(cortar_no=cortar_no, page=page)
                except KeyboardInterrupt:
                    return {
                        'cortarNo': cortar_no,
                        'stoppedPage': page,
                        'reason': 'interrupted'
                    }
                if isinstance(data, dict) and 'articleList' in data:
                    retry_ok = True
                    break
            if not retry_ok:
                return {
                    'cortarNo': cortar_no,
                    'stoppedPage': page,
                    'reason': 'page-fetch-failed'
                }
        articles = data.get('articleList', [])
        articleNos = [a.get('articleNo') for a in articles if a.get('articleNo')]
        for aid in articleNos:
            article_ids.add(aid)
        append_article_page({
            'cortarNo': cortar_no,
            'page': page,
            'isMoreData': data.get('isMoreData'),
            'count': len(articles),
            'articleNos': articleNos,
        })
        total_pages += 1
        total_articles += len(articles)
        if verbose:
            print(f"[collect] cortar={cortar_no} page={page} count={len(articles)} isMore={data.get('isMoreData')}")
        if not data.get('isMoreData'):
            break
        page += 1
        if max_pages and page > max_pages:
            return {
                'cortarNo': cortar_no,
                'stoppedPage': page - 1,
                'reason': 'max-pages'
            }
        try:
            safe_sleep(sleep_base)
        except KeyboardInterrupt:
            return {
                'cortarNo': cortar_no,
                'stoppedPage': page,
                'reason': 'interrupted'
            }
    return {
        'cortarNo': cortar_no,
        'pages': total_pages,
        'articles': total_articles,
        'reason': 'completed'
    }


def main():
    ap = argparse.ArgumentParser(description='전국 cortar 단위 article 수집 (스켈레톤)')
    ap.add_argument('--cortar-cache', default='data/cortar_cache.json', help='cortar_ingest 출력 JSON')
    ap.add_argument('--resume', action='store_true', help='checkpoint 사용 재개')
    ap.add_argument('--max-pages', type=int, default=None, help='cortarNo 당 최대 페이지 (테스트용)')
    ap.add_argument('--flush-interval', type=int, default=500, help='article set flush 간격 (개수)')
    ap.add_argument('--sleep', type=float, default=1.8, help='페이지 간 최소 sleep')
    ap.add_argument('--limit', type=int, default=0, help='테스트용 cortar 개수 제한 (0=무제한)')
    ap.add_argument('--verbose', action='store_true', help='진행 상황 콘솔 출력')
    ap.add_argument('--checkpoint-pages', type=int, default=0, help='>0 이면 각 cortar 처리 후 누적 페이지 수가 배수일 때 강제 flush + checkpoint')
    args = ap.parse_args()

    client = NaverLandClient()
    client.initialize_session()

    cortar_cache_path = Path(args.cortar_cache)
    cortar_list = load_cortar_cache(cortar_cache_path)
    if args.limit:
        cortar_list = cortar_list[:args.limit]

    checkpoint = load_checkpoint() if args.resume else {}
    start_index = checkpoint.get('index', 0)

    stats = load_stats()
    stats.setdefault('processedCortars', 0)
    stats.setdefault('totalArticles', 0)
    stats.setdefault('failures', 0)
    stats.setdefault('lastUpdate', time.time())

    article_ids: Set[str] = set()

    try:
        accumulated_pages = 0
        for idx in range(start_index, len(cortar_list)):
            entry = cortar_list[idx]
            cortar_no = entry['cortarNo']
            result = collect_for_cortar(
                client,
                cortar_no,
                max_pages=args.max_pages,
                sleep_base=args.sleep,
                article_ids=article_ids,
                verbose=args.verbose,
            )
            if result.get('reason') != 'completed':
                stats['failures'] += 1
            else:
                stats['processedCortars'] += 1
                stats['totalArticles'] += result.get('articles', 0)
                accumulated_pages += result.get('pages', 0)
            if args.verbose:
                print(f"[checkpoint] idx={idx} cortar={cortar_no} reason={result.get('reason')}")
            # Flush interval
            if len(article_ids) >= args.flush_interval:
                flush_unique_ids(article_ids)
                article_ids.clear()
                if args.verbose:
                    print(f"[flush] unique ids flushed (interval >= {args.flush_interval})")

            # checkpoint-pages 옵션 처리
            if args.checkpoint_pages and accumulated_pages >= args.checkpoint_pages:
                if args.verbose:
                    print(f"[checkpoint-pages] accumulated_pages={accumulated_pages} >= {args.checkpoint_pages} -> flush + save")
                flush_unique_ids(article_ids)
                article_ids.clear()
                accumulated_pages = 0
                stats['lastUpdate'] = time.time()
                save_stats(stats)
                save_checkpoint({'index': idx + 1, 'cortarNo': cortar_no, 'note': 'checkpoint-pages'})
                continue
            # Save stats + checkpoint
            stats['lastUpdate'] = time.time()
            save_stats(stats)
            save_checkpoint({'index': idx + 1, 'cortarNo': cortar_no})
    except KeyboardInterrupt:
        print('\n[interrupt] Ctrl+C 감지: 상태 저장 중...')
        flush_unique_ids(article_ids)
        save_stats(stats)
        print('[interrupt] 저장 완료. 종료합니다.')
        return

    flush_unique_ids(article_ids)
    article_ids.clear()
    save_stats(stats)
    print('[nationwide_collect] done')


if __name__ == '__main__':
    main()
