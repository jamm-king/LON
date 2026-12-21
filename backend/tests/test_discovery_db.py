"""matches 테이블과 get_chat_pair, 메신저 방 개설 연동 (T06 일부). RUN_DB_TESTS=1 일 때만 실행."""
from uuid import UUID, uuid4

import bcrypt
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.discovery import service
from app.discovery.models import Match
from app.messenger.exceptions import RoomNotFoundError
from app.messenger.router import get_ws_service_factory

pytestmark = pytest.mark.db


async def ensure_users_and_matches() -> None:
    pw = bcrypt.hashpw(b"lon-test-db", bcrypt.gensalt()).decode()
    async with SessionLocal() as db:
        for uid in (7, 8, 9):
            await db.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, nickname) "
                    "VALUES (:id, :email, :pw, :nick) ON CONFLICT DO NOTHING"
                ),
                {"id": uid, "email": f"tester{uid}@example.com", "pw": pw, "nick": f"테스터{uid}"},
            )
        for m in service.DEMO_MATCHES:
            await db.execute(
                text(
                    "INSERT INTO matches (id, user_a, user_b, can_chat) VALUES (:id, :a, :b, :c) "
                    "ON CONFLICT (id) DO NOTHING"
                ),
                {"id": m.id, "a": m.user_a, "b": m.user_b, "c": m.can_chat},
            )
        await db.commit()


async def new_match(user_a: int, user_b: int, can_chat: bool) -> UUID:
    async with SessionLocal() as db:
        match = Match(user_a=user_a, user_b=user_b, can_chat=can_chat)
        db.add(match)
        await db.commit()
        return match.id


async def test_matches_list_partner_nickname_and_can_chat(client, users, login_as):
    await ensure_users_and_matches()
    login_as(users[7])

    response = await client.get("/v1/matches")

    assert response.status_code == 200
    items = {item["id"]: item for item in response.json()["items"]}
    assert items[str(service.ALLOWED_MATCH_ID)] == {
        "id": str(service.ALLOWED_MATCH_ID),
        "nickname": "테스터8",
        "can_chat": True,
    }
    assert items[str(service.FORBIDDEN_MATCH_ID)]["can_chat"] is False


async def test_matches_from_other_side_and_newest_first(client, users, login_as):
    await ensure_users_and_matches()
    newest = await new_match(8, 9, True)
    login_as(users[8])

    items = (await client.get("/v1/matches")).json()["items"]

    assert items[0] == {"id": str(newest), "nickname": "테스터9", "can_chat": True}
    assert {item["nickname"] for item in items[1:]} >= {"테스터7"}


async def test_matches_exclude_others(client, users, login_as):
    await ensure_users_and_matches()
    login_as(users[9])
    ids = {item["id"] for item in (await client.get("/v1/matches")).json()["items"]}
    assert str(service.ALLOWED_MATCH_ID) not in ids


async def test_self_or_reversed_pair_is_rejected():
    await ensure_users_and_matches()
    for user_a, user_b in ((8, 7), (7, 7)):
        with pytest.raises(IntegrityError):
            await new_match(user_a, user_b, True)


async def test_get_chat_pair_from_table():
    await ensure_users_and_matches()

    assert await service.get_chat_pair(8, service.ALLOWED_MATCH_ID) == (7, 8)
    with pytest.raises(service.ChatNotAllowed):
        await service.get_chat_pair(7, service.FORBIDDEN_MATCH_ID)
    for actor_id, match_id in ((9, service.ALLOWED_MATCH_ID), (9, service.FORBIDDEN_MATCH_ID), (7, uuid4())):
        with pytest.raises(service.MatchNotFound):
            await service.get_chat_pair(actor_id, match_id)


async def test_revoked_match_stops_chat():
    await ensure_users_and_matches()
    match_id = await new_match(7, 8, True)
    async with SessionLocal() as db:
        await db.execute(
            text("UPDATE matches SET can_chat = false, updated_at = now() WHERE id = :id"), {"id": match_id}
        )
        await db.commit()

    with pytest.raises(service.ChatNotAllowed):
        await service.get_chat_pair(7, match_id)


async def test_messenger_opens_room_only_for_allowed_table_match(client, users, login_as):
    """C 의 POST /v1/rooms 가 D 의 matches 로 권한을 확인한다 (INT-04)."""
    await ensure_users_and_matches()
    allowed = await new_match(7, 8, True)
    refused = await new_match(7, 8, False)

    login_as(users[7])
    first = await client.post("/v1/rooms", json={"match_id": str(allowed)})
    login_as(users[8])
    again = await client.post("/v1/rooms", json={"match_id": str(allowed)})
    assert first.status_code == 201
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]

    login_as(users[7])
    forbidden = await client.post("/v1/rooms", json={"match_id": str(refused)})
    assert forbidden.status_code == 403 and forbidden.json()["code"] == "CHAT_NOT_ALLOWED"

    login_as(users[9])
    outsider = await client.post("/v1/rooms", json={"match_id": str(allowed)})
    assert outsider.status_code == 404 and outsider.json()["code"] == "MATCH_NOT_FOUND"

    # WebSocket 도 메시지마다 여는 세션 하나로 matches 를 확인한다
    room_id = UUID(first.json()["id"])
    factory = get_ws_service_factory()
    async with factory() as messenger:
        assert (await messenger.verify_room_access(8, room_id)).id == room_id
    async with factory() as messenger:
        with pytest.raises(RoomNotFoundError):
            await messenger.verify_room_access(9, room_id)
