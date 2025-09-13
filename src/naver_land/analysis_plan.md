# 분석 계획 (여관/모텔 매물 대상)

## 1. 엔드포인트 패턴 수집
- 모바일 지도: https://m.land.naver.com/map/<lat>:<lon>:<zoom>/<categories>/<dealTypes>
- 실제 XHR: 지도 이동시 호출되는 JSON API (예상 도메인: new.land.naver.com/api / m.land.naver.com/estate/ajax ... 등)
- 수집 방법: 브라우저 F12 → Network → XHR → region 이동 / 확대 축소 기록 (현재 자동화 환경에선 429 많으므로 로컬 브라우저 HAR 필요)

## 2. 좌표 vs 행정동(법정동) 판단
- 좌표 기반일 경우: bounds 또는 center + zoom + tiles
- 행정동 기반일 경우: cortarNo, cortarNoArr, landRegionCode 등의 파라미터
- 혼합형: 지도는 좌표, 목록 클릭 시 행정동 코드 전송

## 3. 여관/모텔 코드 식별
- 후보: SGJT, JWJT, HOJT 등의 약어 중 숙박관련 의미 추론 필요
- 실제 목록에서 title/type 필드 매핑 후 역추적
- 전략: 다중 카테고리 요청 후 결과 JSON의 category/type code 빈도분석

## 4. 페이지네이션 / 스크롤 메커니즘
- 무한스크롤: from, size, page, pageSize, start, limit, lastSeenId, cursor, bizNo 등 존재 여부 확인
- 지도 범위 내 수량 제한 시: cluster 레벨 (집계) → 특정 cluster 클릭 시 상세 목록 API 재호출

## 5. 전국 수집 전략
- 좌표 격자: 전국 경계 (위경도 bbox) → 줌 레벨별 타일 순회, 중복 제거 (매물 id set)
- 행정동 코드: 시/도 → 시/군/구 → 읍/면/동 코드 트리 순회
- Rate limit 대응: 지연, User-Agent 로테이션, 에러 재시도, 시간 분산

## 6. 상세페이지 API
- 목록 JSON 내부 id/atclNo/docNo 추정 필드 → /detail/<id> 와 같은 엔드포인트
- 추가: 사진, 옵션, 가격변동, 중개업소 정보 별도 API 존재 가능

## 7. Python 구조 초안
```
naver_land/
  session.py        # 세션/재시도/슬립
  crawler.py        # 지도격자 or 코드 순회 로직
  parser.py         # JSON -> 표준 dataclass 변환
  storage.py        # CSV/SQLite 저장
  constants.py      # 코드 매핑
  analysis_plan.md  # 분석 계획
```

## 8. 다음 보완 필요
- 실제 XHR 캡처 후 엔드포인트/파라미터 real data 반영
- 여관/모텔 실제 코드 확정 → constants 업데이트
- anti-bot 헤더 (X-Requested-With, cookies) 목록화
- 동시성(비추천) vs 순차 수집 안전속도 결정
