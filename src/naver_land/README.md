# naver_land

연습용 네이버 부동산(모바일) 매물 API 역분석 프로젝트 구조 초안.

## 목표
- 여관/모텔 (숙박업) 관련 매물 수집 경로 파악
- 좌표 기반 vs 법정동 코드 기반 수집 방식 구분
- 페이지네이션/스크롤 로딩 메커니즘 규명
- 전국 단위 수집 전략 설계

## 현재 방향 (간소화)
- 추측·퍼즈 기반 파라미터 실험 제거
- 실제 브라우저 트래픽(intercept)을 통한 확정된 엔드포인트/파라미터 수집
- 최소 핵심 컴포넌트: session, client(필수 메서드), browser_intercept, cluster/article 추출기

## 엔드포인트 (확인/인터셉트 대상)

확인된 주요 endpoint:
- `/api/articles/clusters` : 지도 bounds + zoom (topLat,bottomLat,leftLon,rightLon,zoom) 및 필터(cortarNo, realEstateType, tradeType,...)
- `/api/articles` : 목록 페이지(page, order, cortarNo, tradeType, realEstateType, price/area/rent 필터, tag)
- `/api/cortars` : 중심좌표 + zoom -> 행정경계(cortarVertexLists) 반환
- `/api/complexes/single-markers/2.0` : 단지/마커 정보

주요 쿼리 파라미터 빈도: zoom, bounds(topLat/bottomLat/leftLon/rightLon), realEstateType, tradeType, cortarNo, page, order 등.

## 구현 요약
- `client.list_articles()` / `client.cluster_articles()` (variants 제거, 확정 경로만)
- `browser_intercept.py` : headful 브라우저에서 실시간 XHR 캡처 (JSONL)
- 쿠키 bootstrap + storageState 주입 지원
- cluster → articleNo 추출기 (`cluster_fetcher.py`)

## 실행 예시
```bash
pip install -e .
python -m playwright install chromium

# 법정동 코드 예시 (임의): 4113510900
naver-land offices --cortar-no 4113510900 --real-estate-type GM:SG --trade-type A1 --max-pages 2 --limit 100 --output offices.jsonl

python -m naver_land.har_capture --lat 37.5665 --lon 126.9780 --zoom 15 --a GM:SG --b A1 --e RETAIL --har offices.har
python -m naver_land.har_analyze --har offices.har --domain new.land.naver.com --print-body-limit 600
```

## 다음 단계 (간결)
1. browser_intercept 결과에서 확정 article 목록/상세 엔드포인트 식별
2. client 에 해당 메서드 최소 구현
3. 전국 단위 수집: 격자 or cortar 경계 자동 분할 전략
4. 429 대응: 인터셉트 기반 실제 호출 간격 복제

