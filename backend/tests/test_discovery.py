import time

import httpx
import pytest

from app.discovery import providers, service, settings


def assert_error(response, status_code, code):
    assert response.status_code == status_code
    body = response.json()
    assert set(body) == {"code", "trace_id"}
    assert body["code"] == code
    assert isinstance(body["trace_id"], str) and body["trace_id"]


# --- POST /v1/recommendations (C-03, C-04, NF-05) ---


async def test_place_card_has_coordinates(client, users, login_as):
    login_as(users[7])
    response = await client.post("/v1/recommendations", json={"kind": "place", "keyword": "성수동 디저트"})

    assert response.status_code == 200
    [card] = response.json()["cards"]
    assert card["kind"] == "place"
    assert card["title"] == "오후의 정원"
    assert card["url"].startswith("https://")
    assert isinstance(card["lat"], float) and isinstance(card["lng"], float)


async def test_gift_card_omits_coordinates(client, users, login_as):
    login_as(users[7])
    response = await client.post("/v1/recommendations", json={"kind": "gift", "keyword": "화해 꽃다발"})

    assert response.status_code == 200
    [card] = response.json()["cards"]
    assert card["kind"] == "gift"
    assert card["lat"] is None and card["lng"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "place", "keyword": "등록되지 않은 키워드"},
        {"kind": "gift", "keyword": "성수동 디저트"},  # 키워드는 있지만 종류가 다르다
    ],
)
async def test_no_result_is_empty_list(client, users, login_as, body):
    login_as(users[7])
    response = await client.post("/v1/recommendations", json=body)
    assert response.status_code == 200
    assert response.json() == {"cards": []}


async def test_provider_failure_is_503(client, users, login_as):
    login_as(users[7])
    response = await client.post("/v1/recommendations", json={"kind": "place", "keyword": service.DEMO_FAIL_KEYWORD})
    assert_error(response, 503, "RECOMMENDATION_UNAVAILABLE")


async def test_provider_timeout_ends_wait(client, users, login_as, monkeypatch):
    monkeypatch.setattr(service, "PROVIDER_TIMEOUT_SECONDS", 0.05)
    login_as(users[7])

    started = time.monotonic()
    response = await client.post("/v1/recommendations", json={"kind": "place", "keyword": service.DEMO_SLOW_KEYWORD})

    assert_error(response, 503, "RECOMMENDATION_UNAVAILABLE")
    assert time.monotonic() - started < 2


@pytest.mark.parametrize(
    "body",
    [
        {"keyword": "성수동 디저트"},
        {"kind": "place"},
        {"kind": "food", "keyword": "성수동 디저트"},
        {"kind": "place", "keyword": ""},
        {"kind": "place", "keyword": "가" * 51},
        {"kind": "place", "keyword": "성수동 디저트", "text": "원문 대화"},
    ],
)
async def test_invalid_recommendation_request(client, users, login_as, body):
    login_as(users[7])
    assert_error(await client.post("/v1/recommendations", json=body), 422, "INVALID_INPUT")


# --- 인증 ---


@pytest.mark.parametrize(
    ("method", "url", "json"),
    [
        ("post", "/v1/recommendations", {"kind": "place", "keyword": "성수동 디저트"}),
        ("get", "/v1/matches", None),
    ],
)
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-jwt"}])
async def test_requires_authentication(client, method, url, json, headers):
    kwargs = {"headers": headers} | ({"json": json} if json else {})
    assert_error(await getattr(client, method)(url, **kwargs), 401, "UNAUTHENTICATED")


# --- 외부 공급자 (응답 형식은 각 API 문서 기준, 실제 호출은 미검증) ---

KAKAO_BODY = {
    "documents": [
        {
            "place_name": "오후의 정원",
            "category_name": "음식점 > 카페 > 디저트카페",
            "address_name": "서울 성동구 성수동2가 1-1",
            "road_address_name": "서울 성동구 연무장길 1",
            "x": "127.0559",
            "y": "37.5446",
            "place_url": "http://place.map.kakao.com/1",
        }
    ]
}
NAVER_BODY = {
    "items": [
        {
            "title": "봄빛 <b>꽃다발</b> &amp; 카드",
            "link": "https://smartstore.example/1",
            "image": "https://shopping-phinf.example/1.jpg",
            "lprice": "25000",
            "mallName": "꽃집",
            "category1": "생활/건강",
            "category3": "꽃다발",
        }
    ]
}


def mock_transport(seen: list[httpx.Request], status: int = 200):
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        body = KAKAO_BODY if "kakao" in request.url.host else NAVER_BODY
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handle)


@pytest.fixture
def live_keys(monkeypatch):
    monkeypatch.setattr(settings, "PROVIDER", "live")
    monkeypatch.setattr(settings, "KAKAO_REST_API_KEY", "kakao-test")
    monkeypatch.setattr(settings, "NAVER_CLIENT_ID", "naver-id")
    monkeypatch.setattr(settings, "NAVER_CLIENT_SECRET", "naver-secret")


async def test_kakao_place_card(live_keys):
    seen = []
    [card] = await providers.live_provider("place", "성수동 디저트", mock_transport(seen))

    assert seen[0].headers["Authorization"] == "KakaoAK kakao-test"
    assert seen[0].url.params["query"] == "성수동 디저트"
    assert card.title == "오후의 정원"
    assert card.subtitle == "성수동2가 · 디저트카페"
    assert card.description == "서울 성동구 연무장길 1"
    assert (card.lat, card.lng) == (37.5446, 127.0559)
    assert card.url == "http://place.map.kakao.com/1"


async def test_naver_gift_card(live_keys):
    seen = []
    [card] = await providers.live_provider("gift", "화해 꽃다발", mock_transport(seen))

    assert seen[0].headers["X-Naver-Client-Id"] == "naver-id"
    assert card.title == "봄빛 꽃다발 & 카드"  # 강조 태그와 엔티티 제거
    assert card.subtitle == "꽃다발 · 꽃집"
    assert card.description == "최저가 25,000원"
    assert card.image_url == "https://shopping-phinf.example/1.jpg"
    assert card.lat is None


async def test_live_http_error_becomes_unavailable(live_keys):
    async def failing(kind, keyword):
        return await providers.live_provider(kind, keyword, mock_transport([], status=500))

    with pytest.raises(service.ProviderUnavailable):
        await service.search_cards("place", "성수동 디저트", provider=failing)


async def test_live_without_keys_falls_back_to_demo(monkeypatch):
    monkeypatch.setattr(settings, "PROVIDER", "live")
    monkeypatch.setattr(settings, "KAKAO_REST_API_KEY", "")
    [card] = await service.search_cards("place", "성수동 디저트")
    assert card.title == "오후의 정원"


async def test_messenger_checker_reuses_given_session(monkeypatch):
    """메신저 checker 는 자기 세션을 D 에 넘긴다. 새 세션을 열지 않는다 (PR 리뷰)."""
    from app.messenger.match_access import discovery_checker

    seen = []

    async def fake_get_chat_pair(actor_id, match_id, db=None):
        seen.append(db)
        return (7, 8)

    monkeypatch.setattr(service, "get_chat_pair", fake_get_chat_pair)
    session = object()
    assert await discovery_checker(session)(7, service.ALLOWED_MATCH_ID) == (7, 8)
    assert seen == [session]
