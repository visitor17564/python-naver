import argparse
import json
from pathlib import Path
from collections import defaultdict, Counter
from typing import Any, Dict, List, Set


def load_events(path: Path):
    with path.open('r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def main():
    ap = argparse.ArgumentParser(description="capture.jsonl 네트워크 인터셉트 요약")
    ap.add_argument('--input', default='capture.jsonl', help='입력 JSONL (browser_intercept.py 결과)')
    ap.add_argument('--out-dir', default='out', help='요약 JSON 출력 디렉터리')
    ap.add_argument('--limit', type=int, default=0, help='디버그용 event 개수 제한 (0=무제한)')
    args = ap.parse_args()

    in_path = Path(args.input)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    article_pages: List[Dict[str, Any]] = []
    clusters_all: List[Dict[str, Any]] = []
    cortars: List[Dict[str, Any]] = []

    article_nos: Set[str] = set()
    cluster_key_counter = Counter()
    cluster_count_hist = Counter()
    page_count = 0
    earliest_ts = None
    latest_ts = None

    for i, ev in enumerate(load_events(in_path)):
        if args.limit and i >= args.limit:
            break
        ts = ev.get('ts')
        if ts is not None:
            if earliest_ts is None or ts < earliest_ts:
                earliest_ts = ts
            if latest_ts is None or ts > latest_ts:
                latest_ts = ts
        if ev.get('type') != 'response':
            continue
        url = ev.get('url', '')
        body = ev.get('body')
        if not body:
            continue
        # /api/articles (목록)
        if '/api/articles?' in url:
            if isinstance(body, dict) and 'articleList' in body:
                page_count += 1
                # 추출
                article_pages.append({
                    'url': url,
                    'count': len(body.get('articleList', [])),
                    'isMoreData': body.get('isMoreData'),
                })
                for a in body.get('articleList', []):
                    no = a.get('articleNo')
                    if no:
                        article_nos.add(no)
        # /api/articles/clusters (클러스터)
        elif '/api/articles/clusters' in url:
            if isinstance(body, list):
                clusters_all.extend(body)
                for c in body:
                    cluster_count_hist[c.get('count', 0)] += 1
                    for k in ('markerId', 'markerType', 'clusterDiameterRatioInLgeohashBox', 'clusterShowingTypeDiameterRatio'):
                        if k in c:
                            cluster_key_counter[k] += 1
        # /api/cortars (행정경계)
        elif '/api/cortars' in url:
            if isinstance(body, dict) and 'cortarNo' in body:
                cortars.append({
                    'cortarNo': body.get('cortarNo'),
                    'cortarName': body.get('cortarName'),
                    'cortarType': body.get('cortarType'),
                    'centerLat': body.get('centerLat'),
                    'centerLon': body.get('centerLon'),
                    'zoom': body.get('cortarZoom'),
                })

    # 중복 제거된 articleNos -> 리스트
    article_list_all = sorted(article_nos)

    # 클러스터 집계: markerId 별 최대 count
    by_marker: Dict[str, Dict[str, Any]] = {}
    for c in clusters_all:
        mid = c.get('markerId')
        if not mid:
            continue
        cur = by_marker.get(mid)
        cnt = c.get('count', 0)
        if (cur is None) or (cnt > cur.get('count', 0)):
            by_marker[mid] = {
                'markerId': mid,
                'count': cnt,
                'markerType': c.get('markerType'),
                'lat': c.get('latitude'),
                'lon': c.get('longitude'),
                'bbox': {
                    'topLat': c.get('topLat'), 'bottomLat': c.get('bottomLat'),
                    'leftLon': c.get('leftLon'), 'rightLon': c.get('rightLon')
                }
            }

    # stats 생성
    stats = {
        'pages': page_count,
        'uniqueArticles': len(article_list_all),
        'clustersObserved': len(clusters_all),
        'uniqueMarkers': len(by_marker),
        'clusterKeyPresence': dict(cluster_key_counter),
        'clusterCountHistogram': dict(sorted(cluster_count_hist.items())),
        'timeSpan': {'start': earliest_ts, 'end': latest_ts, 'duration': (latest_ts - earliest_ts) if (earliest_ts and latest_ts) else None}
    }

    # 출력
    (out_dir / 'articles.json').write_text(json.dumps(article_list_all, ensure_ascii=False, indent=2), encoding='utf-8')
    (out_dir / 'article_pages.json').write_text(json.dumps(article_pages, ensure_ascii=False, indent=2), encoding='utf-8')
    (out_dir / 'clusters.json').write_text(json.dumps(list(by_marker.values()), ensure_ascii=False, indent=2), encoding='utf-8')
    (out_dir / 'cortars.json').write_text(json.dumps(cortars, ensure_ascii=False, indent=2), encoding='utf-8')
    (out_dir / 'stats.json').write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding='utf-8')

    print(f"[parse_capture] pages={page_count} uniqueArticles={len(article_list_all)} uniqueMarkers={len(by_marker)} cortars={len(cortars)}")
    print(f"[parse_capture] stats 출력 -> {out_dir}")


if __name__ == '__main__':
    main()
