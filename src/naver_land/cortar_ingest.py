"""법정동(행정동) 코드 CSV -> 내부 cortar 리스트 변환 유틸.

입력 CSV 예시 컬럼:
  idx,si_nm,gu_nm,dn_nm,ri_nm,si_cd,gu_cd,dn_cd,ri_cd,x,y,old_cd,hide,_pnu,_address,old_dt,new_dt

변환 규칙:
 - _pnu (10자리) => cortarNo 로 간주 (네이버 API cortarNo 동일 길이/패턴)
 - level 결정:
     si_cd !=0 and gu_cd==0 -> level=1 (시/도)
     gu_cd !=0 and dn_cd==0 -> level=2 (시/군/구)
     dn_cd !=0 and ri_cd==0 -> level=3 (동/읍/면)
     ri_cd !=0              -> level=4 (리)
 - 전국 수집 1차 타겟: level=3 (동 단위)

출력:
  JSON (기본: cortar_cache.json) 구조 예:
  [
    {"cortarNo":"4113510300","name":"정자동","address":"경기도 성남시 분당구 정자동","level":3,"lat":37.3675,"lon":127.1127},
    ...
  ]

사용:
  python -m naver_land.cortar_ingest --csv tx_cd_adrs_202509140147.csv --out data/cortar_cache.json --level 3

옵션:
  --include-level4 포함 시 level 4(리)까지 출력
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
import argparse
from typing import List, Dict, Any


def detect_level(row: dict) -> int:
    si_cd = int(row.get('si_cd') or 0)
    gu_cd = int(row.get('gu_cd') or 0)
    dn_cd = int(row.get('dn_cd') or 0)
    ri_cd = int(row.get('ri_cd') or 0)
    if si_cd and not gu_cd:
        return 1
    if gu_cd and not dn_cd:
        return 2
    if dn_cd and not ri_cd:
        return 3
    if ri_cd:
        return 4
    return 0


def load_cortar(csv_path: Path, *, target_level: int = 3, include_level4: bool = False) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    with csv_path.open('r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            pnu = row.get('_pnu') or ''
            if len(pnu) != 10:
                continue
            level = detect_level(row)
            if level == target_level or (include_level4 and level == 4):
                name_parts = [row.get('si_nm') or '', row.get('gu_nm') or '', row.get('dn_nm') or '']
                # 리 단위인 경우 dn_nm 대신 ri_nm
                if level == 4:
                    name_parts.append(row.get('ri_nm') or '')
                address = ' '.join([p for p in name_parts if p])
                try:
                    lon = float(row.get('x')) if row.get('x') else None
                    lat = float(row.get('y')) if row.get('y') else None
                except ValueError:
                    lon = lat = None
                results.append({
                    'cortarNo': pnu,
                    'name': row.get('dn_nm') or row.get('ri_nm') or row.get('gu_nm') or row.get('si_nm'),
                    'address': address,
                    'level': level,
                    'lat': lat,
                    'lon': lon,
                })
    return results


def main():
    ap = argparse.ArgumentParser(description='법정동 코드 CSV -> cortar 리스트 변환')
    ap.add_argument('--csv', required=True, help='입력 CSV 경로')
    ap.add_argument('--out', default='data/cortar_cache.json', help='출력 JSON 경로')
    ap.add_argument('--level', type=int, default=3, help='타겟 level (기본 3=동)')
    ap.add_argument('--include-level4', action='store_true', help='리 단위도 포함')
    args = ap.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        raise SystemExit(f"CSV not found: {csv_path}")
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    data = load_cortar(csv_path, target_level=args.level, include_level4=args.include_level4)
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"[cortar_ingest] total={len(data)} saved -> {out_path}")


if __name__ == '__main__':
    main()
