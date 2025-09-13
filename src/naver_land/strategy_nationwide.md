# 전국 수집 전략 초안

## 목표
- 네이버 Land 상가/오피스/숙박 (실제 활용 목적 필터 확장 가능) 매물 전국 단위 articleNo 및 메타데이터 수집.
- 최소한의 재요청 & Rate Limit 우회 (합법적/비침해 범위 내 트래픽 최소화).

## 핵심 입력
1. `cortar_cache.json` (법정동 level=3 / 선택적 level=4 포함)
2. 세션/쿠키: `LandSession.bootstrap()` + 브라우저 state 필요 시 Playwright 연동
3. 인터셉트 기반 확정 엔드포인트:
   - `/api/articles?cortarNo=...&page=N&order=rank&...`
   - `/api/articles/clusters?cortarNo=...&zoom=Z&leftLon=...&rightLon=...&topLat=...&bottomLat=...`
   - `/api/cortars?centerLat=...&centerLon=...&zoom=Z` (행정경계 확인/보정)

## 기본 순회 알고리즘
1. cortar 리스트 로드 (동 level=3)
2. 각 cortarNo 에 대해 페이지 루프:
   - page=1 호출 -> `isMoreData` 검사
   - while isMoreData:
       page += 1
       실패(비200, 빈 응답) 시 재시도 ≤3 회, 초과면 해당 cortarNo 중단
3. Article dedupe: 전역 set (메모리 임계치 도달시 chunk flush → disk + BloomFilter 또는 sorted merge)
4. 각 page 결과는 즉시 JSON Lines append (`data/articles_{yyyymmdd}.jsonl`)
5. Checkpoint (`state/nationwide_checkpoint.json`): {"lastIndex": i, "cortarNo": "...", "page": N}

## 과밀 지역 보조 (Cluster Assist)
`isMoreData` 가 매우 많은 page(예: 30+ 예상) 또는 page1 에서 articleList 길이 ≥ 임계(예: 200) 경우:
1. 중심 좌표 추정 (page1 articleList median lat/lon)
2. 해당 영역 zoom=16 기준 cluster 호출 → 큰 count (예: count>=80) 클러스터 bbox 추출
3. bbox 4-way 분할 (top/bottom, left/right) 후 다시 `/api/articles` 호출 방식이 직접 존재하지 않음 → 대안 필요:
   - 관찰: current `/api/articles` 는 bounds 파라미터 미사용 (cortarNo 기반 정적 리스트)
   - 결론: cluster 세분화는 article 개별 목록을 바로 늘리지 못함 (추가 엔드포인트 필요)
4. 따라서 과밀 제어는 **cortar 단위 페이지네이션** 으로만 처리 (추가로 UI 조작 기반 인터셉트에서 더 깊은 page 로드 자동화 필요 시 Playwright)

## Playwright 연동 확장 (추후)
브라우저에서 '더보기' 버튼/스크롤 기반 추가 page 로딩 인터셉트 확보:
1. `browser_intercept.py` 변형: 특정 cortarNo 로 offices 페이지 진입 → 자동 스크롤/더보기 클릭 → XHR 캡처
2. isMoreData false 될 때까지 반복 → capture.jsonl 축적 후 parse → offline merge

## Rate Limit & 안정성
- 기본 sleep: 1.5~2.0s (429 시 지수 증가 최대 10s)
- 404/403 3회 연속: 해당 cortarNo skip 로그
- 연속 네트워크 오류 5회: 전체 프로세스 60초 휴면 후 재개

## 출력 구조
```
data/
  cortar_cache.json            # ingest
  articles_20250914.jsonl      # raw pages append (한 줄: {cortarNo,page,isMoreData,articles:[...]})
  unique_article_ids.txt       # 주기적 flush (정렬된 articleNo)
  stats.json                   # 누적 통계 (processed cortar 수, total articles, duplicates, retry counts)
state/
  nationwide_checkpoint.json   # 재시작 지점
```

## 향후 세부 구현 단계
1. ingest 유틸 (완료)
2. orchestrator 스크립트 초안 (nationwide_collect.py) 작성
3. Playwright page auto-scroll 옵션 (선택)
4. detail endpoint 확정 → 상세 정보 enrichment 단계 분리 (batch detail fetch, rate limit 완화)

## 리스크 / TODO
- 상세 조회 API 경로 미확정
- cluster → article direct pivot endpoint 여부 추가 캡처 필요
- tradeType / realEstateType 조합 늘릴 경우 폭발적 요청 증가 (필요 최소만 사용)
- 대량 중복 제거 최적화 (메모리 한계 → 외부 정렬)
