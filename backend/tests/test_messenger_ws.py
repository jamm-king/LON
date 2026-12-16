import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
import pytest
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.auth import ALGORITHM, bearer, create_token, get_current_user
from app.config import JWT_SECRET
from app.main import app
from app.messenger.exceptions import ChatNotAllowedError, MatchNotFoundError
from app.messenger.match_access import (
    DEMO_ALLOWED_MATCH_ID,
    DEMO_FORBIDDEN_MATCH_ID,
    default_get_chat_pair,
)
from app.messenger.router import (
    get_chat_pair_checker,
    get_messenger_repository,
    get_room_pubsub,
    get_ws_authenticator,
    get_ws_service_factory,
)
from app.messenger.service import MessengerService
from app.messenger.ws_auth import authenticate_ws_connection
from tests.messenger_fakes import InMemoryMessengerRepository, InMemoryRoomPubSub


class WsEnv:
    def __init__(self, users) -> None:
        self.repo = InMemoryMessengerRepository()
        self.pubsub = InMemoryRoomPubSub()
        self.users = users
        self.checker = default_get_chat_pair

    async def load_user(self, user_id: int):
        return self.users.get(user_id)

    async def authenticate(self, websocket):
        return await authenticate_ws_connection(websocket, user_loader=self.load_user)

    @asynccontextmanager
    async def service_factory(self) -> AsyncIterator[MessengerService]:
        yield MessengerService(repo=self.repo, get_chat_pair=self.checker)


@pytest.fixture
def ws_env(users):
    env = WsEnv(users)

    async def current_user_from_token(
        cred: HTTPAuthorizationCredentials = Depends(bearer),
    ):
        try:
            user_id = int(
                jwt.decode(cred.credentials, JWT_SECRET, algorithms=[ALGORITHM])["sub"]
            )
        except (jwt.InvalidTokenError, KeyError, ValueError):
            raise HTTPException(401, "invalid token")
        user = env.users.get(user_id)
        if user is None:
            raise HTTPException(401, "invalid token")
        return user

    app.dependency_overrides[get_current_user] = current_user_from_token
    app.dependency_overrides[get_messenger_repository] = lambda: env.repo
    app.dependency_overrides[get_room_pubsub] = lambda: env.pubsub
    app.dependency_overrides[get_chat_pair_checker] = lambda: env.checker
    app.dependency_overrides[get_ws_authenticator] = lambda: env.authenticate
    app.dependency_overrides[get_ws_service_factory] = lambda: env.service_factory
    try:
        yield env
    finally:
        for dep in (
            get_current_user,
            get_messenger_repository,
            get_room_pubsub,
            get_chat_pair_checker,
            get_ws_authenticator,
            get_ws_service_factory,
        ):
            app.dependency_overrides.pop(dep, None)


def _open_room(test_client: TestClient, token: str, match_id: UUID = DEMO_ALLOWED_MATCH_ID) -> str:
    res = test_client.post(
        "/v1/rooms",
        headers={"Authorization": f"Bearer {token}"},
        json={"match_id": str(match_id)},
    )
    assert res.status_code in (200, 201)
    return res.json()["id"]


def _ws_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_ws_rejects_missing_invalid_and_expired_token(ws_env):
    expired_token = jwt.encode(
        {"sub": "7", "exp": datetime.now(timezone.utc) - timedelta(seconds=10)},
        JWT_SECRET,
        algorithm=ALGORITHM,
    )

    with TestClient(app) as tc:
        room_id = _open_room(tc, create_token(7))
        for headers in ({}, _ws_headers("not-a-jwt"), _ws_headers(expired_token)):
            with pytest.raises(WebSocketDisconnect) as exc_info:
                with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=headers) as ws:
                    ws.receive_json()
            assert exc_info.value.code == 4401


def test_ws_rejects_unknown_room_non_participant_and_forbidden_match(ws_env):
    token7 = create_token(7)
    token9 = create_token(9)
    with TestClient(app) as tc:
        room_id = _open_room(tc, token7)

        # 없는 방 차단
        with pytest.raises(WebSocketDisconnect) as exc_unknown:
            with tc.websocket_connect(f"/v1/rooms/{uuid4()}/ws", headers=_ws_headers(token7)) as ws:
                ws.receive_json()
        assert exc_unknown.value.code == 4403

        # 비참여자 9 차단
        with pytest.raises(WebSocketDisconnect) as exc_outsider:
            with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(token9)) as ws:
                ws.receive_json()
        assert exc_outsider.value.code == 4403

        # 방 개설 후 매칭 권한이 거절 상태로 바뀐 경우
        async def forbid_all(actor_id: int, match_id: UUID) -> tuple[int, int]:
            raise ChatNotAllowedError("chat not allowed")

        ws_env.checker = forbid_all
        with pytest.raises(WebSocketDisconnect) as exc_forbidden:
            with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(token7)) as ws:
                ws.receive_json()
        assert exc_forbidden.value.code == 4403

        # 거절 매칭 자체는 방이 없어야 함
        ws_env.checker = default_get_chat_pair
        res_forbid = tc.post(
            "/v1/rooms",
            headers=_ws_headers(token7),
            json={"match_id": str(DEMO_FORBIDDEN_MATCH_ID)},
        )
        assert res_forbid.status_code == 403


def test_ws_realtime_chat_between_two_participants(ws_env):
    token7 = create_token(7)
    token8 = create_token(8)
    with TestClient(app) as tc:
        room_id = _open_room(tc, token7)

        with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(token7)) as ws7:
            with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(token8)) as ws8:
                ws7.send_json({"type": "send", "client_message_id": "m1", "text": "토요일 어때?"})
                ack7 = ws7.receive_json()
                recv8 = ws8.receive_json()
                assert ack7["type"] == "message"
                assert ack7["seq"] == 1
                assert ack7["sender_id"] == 7
                assert ack7["client_message_id"] == "m1"
                assert ack7["text"] == "토요일 어때?"
                assert recv8 == ack7

                ws8.send_json({"type": "send", "client_message_id": "m2", "text": "오후가 좋아"})
                ack8 = ws8.receive_json()
                recv7 = ws7.receive_json()
                assert ack8["seq"] == 2
                assert ack8["sender_id"] == 8
                assert recv7 == ack8


def test_ws_disconnect_retry_idempotency_and_conflict(ws_env):
    token7 = create_token(7)
    token8 = create_token(8)
    with TestClient(app) as tc:
        room_id = _open_room(tc, token7)

        with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(token8)) as ws8:
            with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(token7)) as ws7:
                ws7.send_json({"type": "send", "client_message_id": "m1", "text": "토요일 어때?"})
                ack1 = ws7.receive_json()
                assert ack1["seq"] == 1
                assert ws8.receive_json()["seq"] == 1

            # 단절 후 재접속해 동일 client_message_id 재전송
            with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(token7)) as ws7_re:
                ws7_re.send_json({"type": "send", "client_message_id": "m1", "text": "토요일 어때?"})
                ack_dup = ws7_re.receive_json()
                assert ack_dup == ack1
                assert ws_env.repo.rooms_by_id[UUID(room_id)].last_seq == 1

                # 동일 ID에 다른 본문이면 MESSAGE_CONFLICT 오류 프레임 반환, 소켓은 유지
                ws7_re.send_json({"type": "send", "client_message_id": "m1", "text": "일요일 어때?"})
                err = ws7_re.receive_json()
                assert err["type"] == "error"
                assert err["code"] == "MESSAGE_CONFLICT"
                assert err["client_message_id"] == "m1"
                assert isinstance(err["trace_id"], str) and err["trace_id"]

                # 오류 후에도 새 메시지 전송 가능 (ws8에는 m1 중복이 아닌 m2만 도착)
                ws7_re.send_json({"type": "send", "client_message_id": "m2", "text": "다시 확인"})
                ack2 = ws7_re.receive_json()
                assert ack2["seq"] == 2
                recv8_next = ws8.receive_json()
                assert recv8_next["seq"] == 2
                assert recv8_next["client_message_id"] == "m2"


def test_ws_redis_drop_recovered_by_http_history(ws_env):
    token7 = create_token(7)
    token8 = create_token(8)
    with TestClient(app) as tc:
        room_id = _open_room(tc, token7)

        with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(token7)) as ws7:
            with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(token8)) as ws8:
                ws_env.pubsub.fail_next_publish = True
                ws7.send_json({"type": "send", "client_message_id": "m1", "text": "누락 테스트 1"})
                ack1 = ws7.receive_json()
                assert ack1["seq"] == 1

                ws7.send_json({"type": "send", "client_message_id": "m2", "text": "정상 전달 2"})
                ack2 = ws7.receive_json()
                assert ack2["seq"] == 2

                # 수신자 8은 seq=1 이 누락되고 seq=2 를 받아 순번 공백을 인지
                recv8 = ws8.receive_json()
                assert recv8["seq"] == 2

        hist = tc.get(f"/v1/rooms/{room_id}/messages?after=0", headers=_ws_headers(token8))
        assert hist.status_code == 200
        body = hist.json()
        assert body["has_more"] is False
        assert [item["seq"] for item in body["items"]] == [1, 2]


def test_ws_mid_session_token_expiry_closes_4401(ws_env):
    token7 = create_token(7)
    short_token = jwt.encode(
        {"sub": "7", "exp": time.time() + 0.25},
        JWT_SECRET,
        algorithm=ALGORITHM,
    )
    with TestClient(app) as tc:
        room_id = _open_room(tc, token7)
        with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(short_token)) as ws:
            time.sleep(0.32)
            ws.send_json({"type": "send", "client_message_id": "m-exp", "text": "만료 후"})
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws.receive_json()
            assert exc_info.value.code == 4401
        assert len(ws_env.repo.messages) == 0


def test_ws_mid_session_permission_revocation_closes_4403(ws_env):
    token7 = create_token(7)
    token8 = create_token(8)
    allowed = {7, 8}

    async def dynamic_checker(actor_id: int, match_id: UUID) -> tuple[int, int]:
        if actor_id not in (7, 8):
            raise MatchNotFoundError("match not found")
        if actor_id not in allowed:
            raise ChatNotAllowedError("chat revoked")
        return (7, 8)

    ws_env.checker = dynamic_checker
    with TestClient(app) as tc:
        room_id = _open_room(tc, token7)

        # 수신자 8 권한 회수 시 브로드캐스트 수신 시점에 4403 종료
        with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(token7)) as ws7:
            with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(token8)) as ws8:
                allowed.remove(8)
                ws7.send_json({"type": "send", "client_message_id": "m1", "text": "첫 발화"})
                assert ws7.receive_json()["seq"] == 1
                with pytest.raises(WebSocketDisconnect) as exc8:
                    ws8.receive_json()
                assert exc8.value.code == 4403

                # 발신자 7도 권한 회수 시 다음 전송에서 4403 종료되며 메시지 미저장
                allowed.remove(7)
                ws7.send_json({"type": "send", "client_message_id": "m2", "text": "차단 발화"})
                with pytest.raises(WebSocketDisconnect) as exc7:
                    ws7.receive_json()
                assert exc7.value.code == 4403

        assert len(ws_env.repo.messages) == 1


def test_ws_invalid_frame_and_ai_request_placeholder(ws_env):
    token7 = create_token(7)
    with TestClient(app) as tc:
        room_id = _open_room(tc, token7)
        with tc.websocket_connect(f"/v1/rooms/{room_id}/ws", headers=_ws_headers(token7)) as ws7:
            ws7.send_text("{broken-json")
            err_json = ws7.receive_json()
            assert err_json["type"] == "error"
            assert err_json["code"] == "INVALID_INPUT"

            ws7.send_json({"type": "send", "client_message_id": "m1", "text": "   "})
            err_blank = ws7.receive_json()
            assert err_blank["type"] == "error"
            assert err_blank["code"] == "INVALID_INPUT"

            ws7.send_json(
                {"type": "ai.request", "request_id": "q1", "mode": "counsel", "seqs": [1], "confirmed": True}
            )
            err_ai = ws7.receive_json()
            assert err_ai["type"] == "error"
            assert err_ai["code"] == "AI_UNAVAILABLE"
            assert err_ai["request_id"] == "q1"

            ws7.send_json({"type": "send", "client_message_id": "m2", "text": "정상 대화"})
            ack = ws7.receive_json()
            assert ack["type"] == "message"
            assert ack["seq"] == 1
