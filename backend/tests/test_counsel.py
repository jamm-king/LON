import json
from uuid import UUID

import pytest
from fakeredis.aioredis import FakeRedis

from app.counsel import store


@pytest.fixture(autouse=True)
async def sessions(monkeypatch):
    rows = {}

    async def save(session):
        rows[session.owner_id, session.id] = session

    async def load(owner, sid):
        return rows.get((owner, sid))

    async with FakeRedis(decode_responses=True) as cache:
        monkeypatch.setattr(store, "redis", cache)
        monkeypatch.setattr(store, "save_session", save)
        monkeypatch.setattr(store, "load_session", load)
        yield cache


TURNS_URL = "/v1/sessions/3dceaf4a-aa05-4e6b-bbdc-b76a65824317/turns"
SESSIONS_URL = "/v1/sessions"
PROMISE_ID = "71074d69-e394-4d93-8342-de108d2b5455"
PROMISE_SUMMARY = (
    '상대와 나의 1:1 대화(메시지 4개). 주요 발화: 상대 "이번 주 토요일에 성수에서 볼래?", '
    '상대 "오후 2시에 성수역 3번 출구 어때?".'
)
SUMMARY_TURN = {"text": "판독 요약을 다시 보여 주세요.", "turn_id": "summary-1"}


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


@pytest.mark.parametrize(
    "body",
    [
        {"persona_id": "mongle"},
        {"persona_id": "mongle", "analysis_id": PROMISE_ID},
    ],
)
async def test_create_session_requires_authentication(client, body):
    response = await client.post(SESSIONS_URL, json=body)
    assert_error(response, 401, "UNAUTHENTICATED")


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"persona_id": "unknown"},
        {"persona_id": "mongle", "analysis_id": "not-a-uuid"},
        {"persona_id": "mongle", "analysis_id": PROMISE_ID, "summary": "임의 요약"},
        {"persona_id": "mongle", "analysis_id": PROMISE_ID, "actor_id": 8},
    ],
)
async def test_create_session_rejects_invalid_input(client, users, login_as, body):
    login_as(users[7])
    assert_error(await client.post(SESSIONS_URL, json=body), 422, "INVALID_INPUT")


@pytest.mark.parametrize("missing", [True, False])
async def test_session_propagates_analysis_errors(client, users, login_as, monkeypatch, missing):
    from app.analysis import public
    from app.analysis.errors import AnalysisNotFound, AnalysisNotReady

    error = AnalysisNotFound() if missing else AnalysisNotReady()

    async def unavailable(actor_id, analysis_id):
        assert actor_id == 7
        raise error

    monkeypatch.setattr(public, "get_summary", unavailable)
    login_as(users[7])
    response = await client.post(
        SESSIONS_URL,
        json={"persona_id": "mongle", "analysis_id": "53f86732-5b6d-4e31-a40a-a0c87187b27b"},
    )
    assert_error(response, error.status_code, error.code)


@pytest.mark.parametrize("persona_id", ["ppiyagi", "mongle", "luv-and-not"])
async def test_summary_is_available_only_on_the_linked_session(
    client, users, login_as, persona_id
):
    login_as(users[7])
    linked = await client.post(
        SESSIONS_URL, json={"persona_id": persona_id, "analysis_id": PROMISE_ID}
    )
    assert linked.status_code == 201
    assert set(linked.json()) == {"id"}
    linked_url = f"{SESSIONS_URL}/{linked.json()['id']}/turns"

    plain = await client.post(SESSIONS_URL, json={"persona_id": persona_id})
    assert plain.status_code == 201
    plain_url = f"{SESSIONS_URL}/{plain.json()['id']}/turns"
    assert plain_url != linked_url

    assert read_events(await client.post(linked_url, json=SUMMARY_TURN)) == [
        ("delta", {"turn_id": "summary-1", "text": "함께 살펴볼까요? "}),
        ("delta", {"turn_id": "summary-1", "text": PROMISE_SUMMARY}),
        ("done", {"turn_id": "summary-1", "hints": []}),
    ]
    for url in (plain_url, TURNS_URL):
        assert_error(await client.post(url, json=SUMMARY_TURN), 422, "INVALID_INPUT")

    login_as(users[8])
    assert_error(await client.post(linked_url, json=SUMMARY_TURN), 404, "SESSION_NOT_FOUND")


async def test_linked_session_keeps_regular_and_interrupted_turns(client, users, login_as):
    login_as(users[8])
    linked = await client.post(
        SESSIONS_URL, json={"persona_id": "mongle", "analysis_id": PROMISE_ID}
    )
    assert linked.status_code == 201
    linked_url = f"{SESSIONS_URL}/{linked.json()['id']}/turns"
    prompts = (
        "친구와 주말 약속을 잡고 싶어요.",
        "토요일 오후가 좋아요.",
        "친구와 약속 장소를 정하고 싶어요.",
    )
    for i, text in enumerate(prompts):
        body = {"text": text, "turn_id": f"turn-{i}"}
        expected = read_events(await client.post(TURNS_URL, json=body))
        assert read_events(await client.post(linked_url, json=body)) == expected

    injected = {**SUMMARY_TURN, "summary": "임의 요약"}
    assert_error(await client.post(linked_url, json=injected), 422, "INVALID_INPUT")


async def test_followup_uses_prior_issue_and_replays_once(client, users, login_as, sessions):
    login_as(users[7])
    for opening, advice in [("친구와 다퉜어요", "서로 진정"), ("약속을 잡고 싶어요", "가능한 시간")]:
        created = await client.post(SESSIONS_URL, json={"persona_id": "ppiyagi"})
        sid = created.json()["id"]
        url = f"{SESSIONS_URL}/{sid}/turns"
        first = {"text": opening, "turn_id": "first"}
        response = await client.post(url, json=first)
        assert "마지막으로 한 말" in response.text
        followup = {"text": "어떻게 할까요?", "turn_id": "next"}
        reply = await client.post(url, json=followup)
        assert opening in reply.text and advice in reply.text
        assert (await client.post(url, json=first)).content == response.content
        assert_error(await client.post(url, json={**first, "text": "다른 내용"}), 409, "TURN_ID_CONFLICT")
        key = store.Checkpoint(7, UUID(sid)).key
        history = json.loads(await sessions.hget(key, "history"))
        assert [item["text"] for item in history] == [opening, followup["text"]]
        assert "".join(history[1]["deltas"]) == "".join(
            data["text"] for event, data in read_events(reply) if event == "delta"
        )


async def test_stale_turn_cannot_commit_or_release_successor(sessions):
    checkpoint = store.Checkpoint(7, UUID(PROMISE_ID))
    await checkpoint.initialize(False)
    async with checkpoint:
        await sessions.set(checkpoint.lock, "successor")
        with pytest.raises(store.CounselError, match="TURN_LEASE_LOST"):
            await checkpoint.commit("one", [], {"text": "old", "deltas": ["old"]})
    assert await sessions.get(checkpoint.lock) == "successor"
    assert await sessions.hget(checkpoint.key, "history") == "[]"


async def test_interrupted_delivery_replays_as_one_complete_turn(client, login_as, users, sessions):
    login_as(users[7])
    sid = (await client.post(SESSIONS_URL, json={"persona_id": "mongle"})).json()["id"]
    url = f"{SESSIONS_URL}/{sid}/turns"
    payload = {"text": "친구와 약속 장소를 정하고 싶어요.", "turn_id": "interrupted"}
    partial = read_events(await client.post(url, json=payload))
    assert all(event == "delta" for event, _ in partial)
    complete = read_events(await client.post(url, json=payload))
    assert complete[:len(partial)] == partial
    assert complete[-1][0] == "done"
    assert read_events(await client.post(url, json=payload)) == complete
    assert_error(await client.post(url, json={**payload, "text": "다른 요청"}), 409, "TURN_ID_CONFLICT")
    assert len(json.loads(await sessions.hget(store.Checkpoint(7, UUID(sid)).key, "history"))) == 1


async def test_advise_uses_only_selected_room_messages():
    import asyncio
    from types import SimpleNamespace
    from app.counsel.public import advise

    first = {"sender_id": 7, "text": "다퉜어요", "room_id": "one"}
    second = SimpleNamespace(sender_id=8, text="약속을 잡자", room_id="two")
    a, b = await asyncio.gather(advise(7, [first]), advise(7, [second]))
    assert "진정" in a and "가능한 시간" not in a
    assert "가능한 시간" in b and "진정" not in b
    for invalid in ([], [first, second], [{"sender_id": 8, "text": " "}]):
        with pytest.raises(store.CounselError, match="INVALID_INPUT"):
            await advise(7, invalid)


async def test_counsel_hints_are_scoped_and_replayed(client, users, login_as):
    login_as(users[7])
    session = await client.post(SESSIONS_URL, json={"persona_id": "luv-and-not"})
    url = f"{SESSIONS_URL}/{session.json()['id']}/turns"

    async def send(key, text):
        events = read_events(await client.post(url, json={"text": text, "turn_id": key}))
        assert events[-1][0] == "done"
        assert all("hints" not in data for _, data in events[:-1])
        return events[-1][1]["hints"]

    assert await send("1", "민수와 성수역에서 만나기로 했어요.") == []
    place = await send("2", "둘이 갈 카페 추천해 줘")
    assert place == [{"kind": "place", "keyword": "성수동 디저트"}]
    assert await send("3", "화해 선물로 뭘 줄까요?") == [
        {"kind": "gift", "keyword": "화해 꽃다발"}
    ]
    assert await send("4", "선물 추천 말고 편지를 쓰고 싶어") == []
    assert await send("5", "성수동 카페에서 싸웠어요.") == []
    assert await send("6", "성수동 카페랑 화해 선물을 추천해 줘") == [
        *place, {"kind": "gift", "keyword": "화해 꽃다발"}
    ]
    assert await send("2", "둘이 갈 카페 추천해 줘") == place
