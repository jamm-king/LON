import asyncio
from uuid import UUID, uuid4

import pytest

from app.main import app
from app.messenger.exceptions import (
    ChatNotAllowedError,
    InvalidInputError,
    MatchNotFoundError,
    MessageConflictError,
)
from app.messenger.match_access import (
    DEMO_ALLOWED_MATCH_ID,
    DEMO_FORBIDDEN_MATCH_ID,
    default_get_chat_pair,
)
from app.messenger.router import get_chat_pair_checker, get_messenger_repository
from app.messenger.service import MessengerService
from tests.messenger_fakes import InMemoryMessengerRepository


@pytest.fixture
def repo():
    r = InMemoryMessengerRepository()
    app.dependency_overrides[get_messenger_repository] = lambda: r
    app.dependency_overrides[get_chat_pair_checker] = lambda: default_get_chat_pair
    yield r
    app.dependency_overrides.pop(get_messenger_repository, None)
    app.dependency_overrides.pop(get_chat_pair_checker, None)


def assert_error(response, status_code: int, code: str) -> None:
    assert response.status_code == status_code
    body = response.json()
    assert set(body) == {"code", "trace_id"}
    assert body["code"] == code
    assert isinstance(body["trace_id"], str) and body["trace_id"]


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-jwt"}])
async def test_messenger_requires_authentication(client, repo, headers):
    r_open = await client.post(
        "/v1/rooms",
        headers=headers,
        json={"match_id": str(DEMO_ALLOWED_MATCH_ID)},
    )
    assert_error(r_open, 401, "UNAUTHENTICATED")

    r_list = await client.get(f"/v1/rooms/{uuid4()}/messages", headers=headers)
    assert_error(r_list, 401, "UNAUTHENTICATED")


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("post", "/v1/rooms", {"match_id": "not-a-uuid"}),
        ("post", "/v1/rooms", {"match_id": str(DEMO_ALLOWED_MATCH_ID), "extra": 1}),
        ("get", "/v1/rooms/not-a-uuid/messages", None),
        ("get", f"/v1/rooms/{uuid4()}/messages?after=-1", None),
    ],
)
async def test_messenger_validation_errors(client, users, login_as, repo, method, path, payload):
    login_as(users[7])
    res = await client.request(method, path, json=payload)
    assert_error(res, 422, "INVALID_INPUT")


async def test_open_room_creates_and_reuses_existing(client, users, login_as, repo):
    login_as(users[7])
    first = await client.post("/v1/rooms", json={"match_id": str(DEMO_ALLOWED_MATCH_ID)})
    assert first.status_code == 201
    room_id = first.json()["id"]
    UUID(room_id)

    login_as(users[8])
    second = await client.post("/v1/rooms", json={"match_id": str(DEMO_ALLOWED_MATCH_ID)})
    assert second.status_code == 200
    assert second.json() == {"id": room_id}


async def test_open_room_concurrent_creates_single_room(client, users, login_as, repo):
    login_as(users[7])
    r1, r2 = await asyncio.gather(
        client.post("/v1/rooms", json={"match_id": str(DEMO_ALLOWED_MATCH_ID)}),
        client.post("/v1/rooms", json={"match_id": str(DEMO_ALLOWED_MATCH_ID)}),
    )
    assert {r1.status_code, r2.status_code} == {200, 201}
    assert r1.json()["id"] == r2.json()["id"]
    assert len(repo.rooms_by_id) == 1


async def test_open_room_forbidden_match(client, users, login_as, repo):
    login_as(users[7])
    res = await client.post("/v1/rooms", json={"match_id": str(DEMO_FORBIDDEN_MATCH_ID)})
    assert_error(res, 403, "CHAT_NOT_ALLOWED")
    assert len(repo.rooms_by_id) == 0


@pytest.mark.parametrize(
    ("actor_id", "match_id"),
    [
        (9, DEMO_ALLOWED_MATCH_ID),
        (7, UUID("99999999-9999-4999-8999-999999999999")),
    ],
)
async def test_open_room_non_participant_or_unknown_match(
    client, users, login_as, repo, actor_id, match_id
):
    login_as(users[actor_id])
    res = await client.post("/v1/rooms", json={"match_id": str(match_id)})
    assert_error(res, 404, "MATCH_NOT_FOUND")
    assert len(repo.rooms_by_id) == 0


async def test_list_messages_empty_and_paginated(client, users, login_as, repo):
    login_as(users[7])
    room_res = await client.post("/v1/rooms", json={"match_id": str(DEMO_ALLOWED_MATCH_ID)})
    room_id = UUID(room_res.json()["id"])

    empty_res = await client.get(f"/v1/rooms/{room_id}/messages")
    assert empty_res.status_code == 200
    assert empty_res.json() == {"items": [], "has_more": False}

    service = MessengerService(repo=repo, get_chat_pair=default_get_chat_pair)
    for i in range(1, 61):
        sender = 7 if i % 2 == 1 else 8
        await service.save_message(sender, room_id, f"m{i}", f"안녕 {i}")

    page1 = await client.get(f"/v1/rooms/{room_id}/messages")
    assert page1.status_code == 200
    body1 = page1.json()
    assert len(body1["items"]) == 50
    assert body1["has_more"] is True
    assert [item["seq"] for item in body1["items"]] == list(range(1, 51))
    first_item = body1["items"][0]
    assert set(first_item) == {
        "room_id",
        "seq",
        "sender_id",
        "client_message_id",
        "text",
        "created_at",
    }
    assert first_item["created_at"].endswith("Z")

    page2 = await client.get(f"/v1/rooms/{room_id}/messages?after=50")
    assert page2.status_code == 200
    body2 = page2.json()
    assert len(body2["items"]) == 10
    assert body2["has_more"] is False
    assert [item["seq"] for item in body2["items"]] == list(range(51, 61))

    page3 = await client.get(f"/v1/rooms/{room_id}/messages?after=60")
    assert page3.status_code == 200
    assert page3.json() == {"items": [], "has_more": False}


async def test_list_messages_access_controls(client, users, login_as, repo):
    login_as(users[7])
    room_id = (
        await client.post("/v1/rooms", json={"match_id": str(DEMO_ALLOWED_MATCH_ID)})
    ).json()["id"]

    # 비참여자 9 차단
    login_as(users[9])
    assert_error(await client.get(f"/v1/rooms/{room_id}/messages"), 404, "ROOM_NOT_FOUND")

    # 없는 방 차단
    login_as(users[7])
    assert_error(await client.get(f"/v1/rooms/{uuid4()}/messages"), 404, "ROOM_NOT_FOUND")

    # 권한이 회수된 매칭 차단
    async def revoked_checker(actor_id: int, match_id: UUID) -> tuple[int, int]:
        if actor_id not in (7, 8):
            raise MatchNotFoundError("match not found")
        raise ChatNotAllowedError("chat revoked")

    app.dependency_overrides[get_chat_pair_checker] = lambda: revoked_checker
    assert_error(await client.get(f"/v1/rooms/{room_id}/messages"), 403, "CHAT_NOT_ALLOWED")


async def test_save_message_idempotency_conflict_and_blank(repo):
    service = MessengerService(repo=repo, get_chat_pair=default_get_chat_pair)
    room, _ = await service.open_room(7, DEMO_ALLOWED_MATCH_ID)

    msg1, created1 = await service.save_message(7, room.id, "c1", "토요일 어때?")
    assert created1 is True
    assert msg1.seq == 1

    msg_dup, created_dup = await service.save_message(7, room.id, "c1", "토요일 어때?")
    assert created_dup is False
    assert msg_dup.seq == 1
    assert repo.rooms_by_id[room.id].last_seq == 1

    with pytest.raises(MessageConflictError):
        await service.save_message(7, room.id, "c1", "일요일로 바꾸자")

    with pytest.raises(InvalidInputError):
        await service.save_message(7, room.id, "c2", "   ")

    with pytest.raises(InvalidInputError):
        await service.save_message(7, room.id, "   ", "hello")
