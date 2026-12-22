"""B HTTP 계약 (docs/contracts.md) · P-01 · T03 · T09."""
import logging
import time
from uuid import uuid4

import pytest

from app.analysis import settings
from app.analysis.router import get_analysis_repository, get_analysis_worker, get_object_storage, wait_detached
from app.main import app
from app.analysis.samples import DISPUTE_FILE, PROMISE_CAPTURE, PROMISE_FILES, read_sample
from tests.analysis_fakes import InMemoryAnalysisRepository, MemoryStorage, SlowModel, make_worker

TXT = read_sample(PROMISE_FILES[0])


@pytest.fixture
def backend():
    repo, store = InMemoryAnalysisRepository(), MemoryStorage()
    app.dependency_overrides[get_analysis_repository] = lambda: repo
    app.dependency_overrides[get_object_storage] = lambda: store
    app.dependency_overrides[get_analysis_worker] = lambda: make_worker(repo, store)
    yield repo, store
    for dep in (get_analysis_repository, get_object_storage, get_analysis_worker):
        app.dependency_overrides.pop(dep, None)


def assert_error(response, status_code: int, code: str) -> None:
    assert response.status_code == status_code
    body = response.json()
    assert set(body) == {"code", "trace_id"}
    assert body["code"] == code and body["trace_id"]


async def _upload(client, data=TXT, kind="interest", name="성수 약속.txt"):
    r = await client.post("/v1/analyses", data={"kind": kind}, files={"file": (name, data)})
    await wait_detached()
    return r


async def _delete(client, analysis_id):
    r = await client.delete(f"/v1/analyses/{analysis_id}")
    await wait_detached()
    return r


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-jwt"}])
async def test_all_routes_require_login(client, backend, headers):
    r = await client.post("/v1/analyses", headers=headers, data={"kind": "interest"}, files={"file": ("a.txt", TXT)})
    assert_error(r, 401, "UNAUTHENTICATED")
    assert r.headers["www-authenticate"] == "Bearer"
    assert_error(await client.get(f"/v1/analyses/{uuid4()}", headers=headers), 401, "UNAUTHENTICATED")
    assert_error(await client.delete(f"/v1/analyses/{uuid4()}", headers=headers), 401, "UNAUTHENTICATED")
    assert backend[0].rows == {}


async def test_upload_returns_202_then_ready_report(client, backend, users, login_as):
    login_as(users[7])
    r = await _upload(client)
    assert r.status_code == 202
    body = r.json()
    assert set(body) == {"id", "status"} and body["status"] == "queued"

    got = await client.get(f"/v1/analyses/{body['id']}")
    assert got.status_code == 200
    data = got.json()
    assert data["status"] == "ready"
    report = data["report"]
    assert report["kind"] == "interest" and report["score"] == 75
    assert "shares" not in report
    assert report["explanation"] == "상대가 먼저 약속을 제안했어요"
    assert report["clues"][0] == {"title": "구체적인 약속을 잡았어요", "detail": "상대가 토요일 성수에서 보자고 했어요."}
    assert report["stats"]["message_count"] == 4
    assert data["hints"] == [{"kind": "place", "keyword": "성수동 디저트"}]
    assert "code" not in data


async def test_t03_dispute_report_shares_sum_100(client, backend, users, login_as):
    login_as(users[7])
    r = await _upload(client, read_sample(DISPUTE_FILE), "dispute")
    data = (await client.get(f"/v1/analyses/{r.json()['id']}")).json()
    report = data["report"]
    assert report["kind"] == "dispute" and "score" not in report
    assert len(report["shares"]) == 2 and sum(report["shares"]) == 100
    assert [c["speaker"] for c in report["clues"]] == [0, 1]
    assert data["hints"] == [{"kind": "gift", "keyword": "화해 꽃다발"}]


async def test_capture_upload_is_read(client, backend, users, login_as):
    login_as(users[7])
    r = await _upload(client, read_sample(PROMISE_CAPTURE), name="대화 캡처.png")
    assert r.status_code == 202
    report = (await client.get(f"/v1/analyses/{r.json()['id']}")).json()["report"]
    # 캡처에는 보낸 시각이 없어 답장 속도를 중간값으로 본다 → 텍스트(75)보다 낮다
    assert report["score"] == 71
    assert report["stats"]["speakers"][0]["avg_reply_seconds"] is None


async def test_unreadable_capture_fails_without_score(client, backend, users, login_as):
    login_as(users[7])
    r = await _upload(client, b"\x89PNG\r\n\x1a\nblurry", name="흐린.png")
    data = (await client.get(f"/v1/analyses/{r.json()['id']}")).json()
    assert data == {"id": r.json()["id"], "status": "failed", "code": "UNREADABLE_CAPTURE"}


async def test_queued_status_before_worker(client, users, login_as):
    repo, store = InMemoryAnalysisRepository(), MemoryStorage()

    class Idle:
        async def run_once(self, analysis_id=None):
            return False

    app.dependency_overrides[get_analysis_repository] = lambda: repo
    app.dependency_overrides[get_object_storage] = lambda: store
    app.dependency_overrides[get_analysis_worker] = lambda: Idle()
    try:
        login_as(users[7])
        r = await _upload(client)
        assert (await client.get(f"/v1/analyses/{r.json()['id']}")).json() == {"id": r.json()["id"], "status": "queued"}
        await repo.claim(None, 60)
        assert (await client.get(f"/v1/analyses/{r.json()['id']}")).json()["status"] == "processing"
    finally:
        for dep in (get_analysis_repository, get_object_storage, get_analysis_worker):
            app.dependency_overrides.pop(dep, None)


@pytest.mark.parametrize(
    ("data", "files", "status", "code"),
    [
        ({"kind": "love"}, {"file": ("a.txt", TXT)}, 422, "INVALID_INPUT"),
        ({}, {"file": ("a.txt", TXT)}, 422, "INVALID_INPUT"),
        ({"kind": "interest"}, None, 422, "INVALID_INPUT"),
        ({"kind": "interest"}, {"file": ("a.txt", b"")}, 422, "EMPTY_FILE"),
        ({"kind": "interest"}, {"file": ("a.pdf", b"%PDF-1.7")}, 415, "UNSUPPORTED_FILE"),
        ({"kind": "interest"}, {"file": ("memo.txt", "그냥 메모".encode())}, 415, "UNSUPPORTED_FILE"),
    ],
)
async def test_upload_validation(client, backend, users, login_as, data, files, status, code):
    login_as(users[7])
    r = await client.post("/v1/analyses", data=data, files=files)
    assert_error(r, status, code)
    assert backend[0].rows == {} and backend[1].objects == {}


async def test_upload_too_large(client, backend, users, login_as, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_BYTES", 100)
    login_as(users[7])
    assert_error(await _upload(client), 422, "FILE_TOO_LARGE")


async def test_storage_outage_is_503(client, backend, users, login_as):
    backend[1].fail_put = True
    login_as(users[7])
    assert_error(await _upload(client), 503, "STORAGE_UNAVAILABLE")


async def test_bad_or_unknown_id(client, backend, users, login_as):
    login_as(users[7])
    assert_error(await client.get("/v1/analyses/not-a-uuid"), 422, "INVALID_INPUT")
    assert_error(await client.get(f"/v1/analyses/{uuid4()}"), 404, "ANALYSIS_NOT_FOUND")
    assert_error(await client.delete(f"/v1/analyses/{uuid4()}"), 404, "ANALYSIS_NOT_FOUND")


async def test_t09_other_user_cannot_read_or_delete(client, backend, users, login_as):
    login_as(users[7])
    analysis_id = (await _upload(client)).json()["id"]
    login_as(users[9])
    assert_error(await client.get(f"/v1/analyses/{analysis_id}"), 404, "ANALYSIS_NOT_FOUND")
    assert_error(await client.delete(f"/v1/analyses/{analysis_id}"), 404, "ANALYSIS_NOT_FOUND")
    login_as(users[7])
    assert (await client.get(f"/v1/analyses/{analysis_id}")).json()["status"] == "ready"


async def test_delete_blocks_reads_and_cleans_storage(client, backend, users, login_as):
    repo, store = backend
    login_as(users[7])
    analysis_id = (await _upload(client)).json()["id"]
    r = await _delete(client, analysis_id)
    assert r.status_code == 202 and r.json() == {"id": analysis_id, "status": "deleting"}
    assert_error(await client.get(f"/v1/analyses/{analysis_id}"), 404, "ANALYSIS_NOT_FOUND")
    assert repo.rows == {} and store.objects == {}
    assert_error(await client.delete(f"/v1/analyses/{analysis_id}"), 404, "ANALYSIS_NOT_FOUND")


async def test_delete_is_repeatable_while_cleanup_pending(client, backend, users, login_as):
    repo, store = backend
    login_as(users[7])
    analysis_id = (await _upload(client)).json()["id"]
    store.fail_delete = True
    assert (await _delete(client, analysis_id)).status_code == 202
    assert (await _delete(client, analysis_id)).status_code == 202
    assert_error(await client.get(f"/v1/analyses/{analysis_id}"), 404, "ANALYSIS_NOT_FOUND")


async def test_trace_ids_differ_per_request(client, backend, users, login_as):
    login_as(users[7])
    a = await client.get(f"/v1/analyses/{uuid4()}")
    b = await client.get(f"/v1/analyses/{uuid4()}")
    assert a.json()["trace_id"] != b.json()["trace_id"]


async def test_nf07_logs_have_no_conversation_or_token(client, backend, users, login_as, caplog):
    login_as(users[7])
    with caplog.at_level(logging.INFO, logger="app.analysis"):
        await client.post(
            "/v1/analyses",
            headers={"Authorization": "Bearer secret-token-value"},
            data={"kind": "interest"},
            files={"file": ("성수 약속.txt", TXT)},
        )
    assert "module=analysis" in caplog.text and "trace_id=" in caplog.text
    for secret in ("secret-token-value", "성수", "민준", "성수 약속.txt"):
        assert secret not in caplog.text


async def test_trace_id_is_saved_with_job(client, backend, users, login_as, caplog):
    login_as(users[7])
    with caplog.at_level(logging.INFO, logger="app.analysis"):
        r = await _upload(client)
    saved = backend[0].rows[__import__("uuid").UUID(r.json()["id"])]["trace_id"]
    assert f"trace_id={saved}" in caplog.text


async def test_nf03_slow_analysis_does_not_hold_the_request(client, backend, users, login_as):
    repo, store = backend
    app.dependency_overrides[get_analysis_worker] = lambda: make_worker(repo, store, model=SlowModel(1.0))
    login_as(users[7])
    started = time.perf_counter()
    r = await client.post("/v1/analyses", data={"kind": "interest"}, files={"file": ("a.txt", TXT)})
    assert r.status_code == 202 and time.perf_counter() - started < 0.9
    got = await client.get(f"/v1/analyses/{r.json()['id']}")
    assert got.json()["status"] in ("queued", "processing")
    await wait_detached()
    assert (await client.get(f"/v1/analyses/{r.json()['id']}")).json()["status"] == "ready"


async def test_waiting_jobs_stay_queued_until_their_turn(client, backend, users, login_as, monkeypatch):
    import asyncio
    import weakref

    from app.analysis import router

    repo, store = backend
    monkeypatch.setattr(settings, "JOB_SLOTS", 1)
    monkeypatch.setattr(router, "_slots", weakref.WeakKeyDictionary())
    app.dependency_overrides[get_analysis_worker] = lambda: make_worker(repo, store, model=SlowModel(0.3))
    login_as(users[7])
    for _ in range(3):
        await client.post("/v1/analyses", data={"kind": "interest"}, files={"file": ("a.txt", TXT)})
    await asyncio.sleep(0.1)
    states = sorted(row["status"] for row in repo.rows.values())
    assert states == ["processing", "queued", "queued"]
    await wait_detached()
    assert {row["status"] for row in repo.rows.values()} == {"ready"}
