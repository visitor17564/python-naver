from naver_land.browser_state import load_cookies_from_storage
from naver_land.client import NaverLandClient

# storageState JSON 파일 이름
STATE_PATH = "state.json"

client = NaverLandClient()
loaded = load_cookies_from_storage(STATE_PATH, client.session, override=True)
print(f"[inject] loaded cookies: {loaded}")

# 부트스트랩은 이미 쿠키가 있다 해도 new.land 추가 hit 로 UA 교체/보강 가능
client.initialize_session()
print("[inject] session initialized (bootstrap)")

# 1페이지 테스트 호출
resp = client.list_articles(
    cortar_no="4113510900",
    page=1,
    trade_type="A1",
    real_estate_type="GM:SG",
)
if resp is None:
    print("[inject] list_articles returned None (status !=200 or parse fail)")
else:
    # 구조 탐색
    keys = list(resp.keys())[:20]
    print(f"[inject] top-level keys: {keys}")
    # 잠정 articles 키 후보
    for k in ("articles", "articleList", "list", "result"):
        v = resp.get(k)
        if isinstance(v, list):
            print(f"[inject] {k} length: {len(v)}")
            if v[:1]:
                print(f"[inject] sample item keys: {list(v[0].keys())[:15]}")
            break

print("[inject] done")
