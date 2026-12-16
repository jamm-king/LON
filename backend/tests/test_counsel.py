import json
from uuid import UUID

import pytest


TURNS_URL = "/v1/sessions/3dceaf4a-aa05-4e6b-bbdc-b76a65824317/turns"
SESSIONS_URL = "/v1/sessions"


def read_events(response):
    assert response.status_code == 200
    assert response.headers["content-type"].split(";", 1)[0] == "text/event-stream"
    assert response.text.endswith("\n\n")

    events = []
    for frame in response.text[:-2].split("\n\n"):
        event, data = frame.splitlines()
        assert event.startswith("event: ")
        assert data.startswith("data: ")
        events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


async def test_follow_up_then_advice(client, users, login_as):
    login_as(users[7])

    question = await client.post(
        TURNS_URL, json={"text": "친구와 주말 약속을 잡고 싶어요.", "turn_id": "a1"}
    )
    assert read_events(question) == [
        ("delta", {"turn_id": "a1", "text": "어떤 시간대에 "}),
        ("delta", {"turn_id": "a1", "text": "만나고 싶으세요?"}),
        ("done", {"turn_id": "a1", "hints": []}),
    ]

    advice = await client.post(
        TURNS_URL, json={"text": "토요일 오후가 좋아요.", "turn_id": "a2"}
    )
    assert read_events(advice) == [
        ("delta", {"turn_id": "a2", "text": "토요일 오후에 만나자고 제안하고, "}),
        ("delta", {"turn_id": "a2", "text": "친구에게 편한 시간도 물어보세요."}),
        ("done", {"turn_id": "a2", "hints": []}),
    ]


async def test_interrupted_turn_ends_without_done(client, users, login_as):
    login_as(users[7])
    response = await client.post(
        TURNS_URL, json={"text": "친구와 약속 장소를 정하고 싶어요.", "turn_id": "a3"}
    )

    assert read_events(response) == [
        ("delta", {"turn_id": "a3", "text": "서로 가기 편한 곳을 "}),
        ("delta", {"turn_id": "a3", "text": "먼저 확인해 보세요. 다음으로 "}),
    ]


def assert_error(response, status_code, code):
    assert response.status_code == status_code
    body = response.json()
    assert set(body) == {"code", "trace_id"}
    assert body["code"] == code
    assert isinstance(body["trace_id"], str) and body["trace_id"]


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-jwt"}])
async def test_turn_requires_authentication(client, headers):
    response = await client.post(
        TURNS_URL,
        headers=headers,
        json={"text": "친구와 주말 약속을 잡고 싶어요.", "turn_id": "a1"},
    )
    assert_error(response, 401, "UNAUTHENTICATED")


@pytest.mark.parametrize(
    "body",
    [
        {"turn_id": "a1"},
        {"text": "친구와 주말 약속을 잡고 싶어요."},
        {"text": "친구와 주말 약속을 잡고 싶어요.", "turn_id": 1},
        {"text": "친구와 주말 약속을 잡고 싶어요.", "turn_id": "a1", "actor_id": 7},
        {"text": "등록되지 않은 합성 입력", "turn_id": "a1"},
    ],
)
async def test_invalid_turn_request(client, users, login_as, body):
    login_as(users[7])
    assert_error(await client.post(TURNS_URL, json=body), 422, "INVALID_INPUT")


async def test_unknown_demo_session(client, users, login_as):
    login_as(users[7])
    response = await client.post(
        "/v1/sessions/unknown/turns",
        json={"text": "친구와 주말 약속을 잡고 싶어요.", "turn_id": "a1"},
    )
    assert_error(response, 404, "SESSION_NOT_FOUND")


async def test_create_sessions_without_analysis_and_open_turns(client, users, login_as):
    login_as(users[7])
    session_ids = set()
    for persona_id in ("ppiyagi", "mongle", "luv-and-not"):
        response = await client.post(SESSIONS_URL, json={"persona_id": persona_id})
        assert response.status_code == 201
        assert set(response.json()) == {"id"}
        session_id = response.json()["id"]
        assert UUID(session_id).version == 4
        session_ids.add(session_id)

        turns_url = f"{SESSIONS_URL}/{session_id}/turns"
        question = await client.post(
            turns_url, json={"text": "친구와 주말 약속을 잡고 싶어요.", "turn_id": "a1"}
        )
        assert read_events(question)[-1] == ("done", {"turn_id": "a1", "hints": []})
        advice = await client.post(
            turns_url, json={"text": "토요일 오후가 좋아요.", "turn_id": "a2"}
        )
        assert read_events(advice)[-1] == ("done", {"turn_id": "a2", "hints": []})

    assert len(session_ids) == 3


async def test_created_session_is_private(client, users, login_as):
    login_as(users[7])
    response = await client.post(SESSIONS_URL, json={"persona_id": "mongle"})
    assert response.status_code == 201
    session_id = response.json()["id"]

    login_as(users[8])
    turn = await client.post(
        f"{SESSIONS_URL}/{session_id}/turns",
        json={"text": "친구와 주말 약속을 잡고 싶어요.", "turn_id": "a1"},
    )
    assert_error(turn, 404, "SESSION_NOT_FOUND")


async def test_create_session_requires_authentication(client):
    response = await client.post(SESSIONS_URL, json={"persona_id": "mongle"})
    assert_error(response, 401, "UNAUTHENTICATED")


@pytest.mark.parametrize("body", [{}, {"persona_id": "unknown"}])
async def test_create_session_rejects_unknown_or_missing_persona(client, users, login_as, body):
    login_as(users[7])
    assert_error(await client.post(SESSIONS_URL, json=body), 422, "INVALID_INPUT")


async def test_create_session_with_analysis_reports_unavailable(client, users, login_as):
    login_as(users[7])
    response = await client.post(
        SESSIONS_URL,
        json={"persona_id": "mongle", "analysis_id": "53f86732-5b6d-4e31-a40a-a0c87187b27b"},
    )
    assert_error(response, 503, "ANALYSIS_UNAVAILABLE")
