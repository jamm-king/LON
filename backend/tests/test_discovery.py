import time
from uuid import UUID

import pytest

from app.discovery import service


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


# --- GET /v1/matches (C-05) ---


async def test_matches_show_partner_and_can_chat(client, users, login_as):
    login_as(users[7])
    response = await client.get("/v1/matches")

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {"id": str(service.ALLOWED_MATCH_ID), "nickname": "테스터8", "can_chat": True},
            {"id": str(service.FORBIDDEN_MATCH_ID), "nickname": "테스터8", "can_chat": False},
            {"id": str(service.SECOND_ALLOWED_MATCH_ID), "nickname": "테스터8", "can_chat": True},
        ]
    }


async def test_matches_show_partner_from_other_side(client, users, login_as):
    login_as(users[8])
    items = (await client.get("/v1/matches")).json()["items"]
    assert {item["nickname"] for item in items} == {"테스터7"}


async def test_non_participant_has_no_matches(client, users, login_as):
    login_as(users[9])
    assert (await client.get("/v1/matches")).json() == {"items": []}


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


# --- get_chat_pair: C 가 방 생성·재접속·전송 때 부른다 (INT-04, T06) ---


@pytest.mark.parametrize("actor_id", [7, 8])
@pytest.mark.parametrize("match_id", [service.ALLOWED_MATCH_ID, service.SECOND_ALLOWED_MATCH_ID])
async def test_chat_pair_for_participants_of_allowed_match(actor_id, match_id):
    assert await service.get_chat_pair(actor_id, match_id) == (7, 8)


@pytest.mark.parametrize(
    ("actor_id", "match_id"),
    [
        (9, service.ALLOWED_MATCH_ID),  # 비참여자
        (9, service.FORBIDDEN_MATCH_ID),  # 비참여자에게는 불허 여부도 알리지 않는다
        (7, UUID("00000000-0000-0000-0000-000000000000")),  # 없는 매칭
    ],
)
async def test_chat_pair_match_not_found(actor_id, match_id):
    with pytest.raises(service.MatchNotFound):
        await service.get_chat_pair(actor_id, match_id)


@pytest.mark.parametrize("actor_id", [7, 8])
async def test_chat_pair_chat_not_allowed(actor_id):
    with pytest.raises(service.ChatNotAllowed):
        await service.get_chat_pair(actor_id, service.FORBIDDEN_MATCH_ID)
