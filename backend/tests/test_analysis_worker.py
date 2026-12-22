"""접수 · 작업자 · 삭제 경합 (NF-03, NF-09, T10, P-03~04)."""
import logging
import time
from uuid import uuid4

import pytest

from app.analysis import public, settings
from app.analysis.errors import (
    AnalysisNotFound,
    AnalysisNotReady,
    AiUnavailable,
    EmptyFile,
    FileTooLarge,
    StorageUnavailable,
    UnsupportedFile,
)
from app.analysis.public import JUDGE_NOTICE, NOT_ENOUGH_FOR_JUDGE, get_summary, judge, search_conversation
from app.analysis.samples import (
    DISPUTE_FILE,
    PROMISE_CAPTURE,
    PROMISE_FILES,
    PROMISE_SEARCH_QUERY,
    PROMISE_SEARCH_SENTENCE,
    read_sample,
)
from app.analysis.service import AnalysisService, detect_source
from tests.analysis_fakes import (
    Clock,
    FlakyModel,
    InMemoryAnalysisRepository,
    MemoryStorage,
    make_worker,
)

TXT = read_sample(PROMISE_FILES[0])


@pytest.fixture
def env():
    repo = InMemoryAnalysisRepository(Clock())
    store = MemoryStorage()
    return repo, store, AnalysisService(repo, store)


async def _submit(service, data=TXT, kind="interest", actor=7):
    return await service.submit(actor, kind, data, "trace-1")


def test_detect_source():
    assert detect_source(TXT) == ("txt", "text/plain; charset=utf-8")
    assert detect_source(read_sample(PROMISE_CAPTURE)) == ("image", "image/png")
    with pytest.raises(EmptyFile):
        detect_source(b"")
    with pytest.raises(UnsupportedFile):
        detect_source(b"%PDF-1.7 binary")


def test_detect_source_size_limit(monkeypatch):
    monkeypatch.setattr(settings, "MAX_UPLOAD_BYTES", 10)
    with pytest.raises(FileTooLarge):
        detect_source(TXT)


async def test_submit_saves_original_and_queues(env):
    repo, store, service = env
    record = await _submit(service)
    assert record.status == "queued" and record.source_type == "txt"
    assert record.object_key == f"7/{record.id}.txt"
    assert store.objects[record.object_key] == TXT
    assert repo.rows[record.id]["trace_id"] == "trace-1"


async def test_submit_capture_uses_png_key(env):
    _, store, service = env
    record = await _submit(service, read_sample(PROMISE_CAPTURE))
    assert record.source_type == "image" and record.object_key.endswith(".png")


async def test_rejected_file_creates_nothing(env):
    repo, store, service = env
    with pytest.raises(UnsupportedFile):
        await _submit(service, "그냥 메모".encode())
    assert repo.rows == {} and store.objects == {}


async def test_storage_failure_creates_no_job(env):
    repo, store, service = env
    store.fail_put = True
    with pytest.raises(StorageUnavailable):
        await _submit(service)
    assert repo.rows == {}


async def test_db_failure_removes_saved_original(env):
    repo, store, service = env
    repo.fail_create = True
    with pytest.raises(RuntimeError):
        await _submit(service)
    assert store.objects == {} and len(store.deleted) == 1


async def test_nf03_one_megabyte_text_is_accepted_quickly(env):
    _, _, service = env
    line = "[민준] [오후 8:01] " + "가" * 80 + "\n"
    big = ("--------------- 2026년 12월 9일 수요일 ---------------\n" + line * 12000).encode()
    assert len(big) >= 1_000_000
    started = time.perf_counter()
    record = await _submit(service, big)
    assert time.perf_counter() - started < 1.0
    assert record.status == "queued"


async def test_worker_completes_interest(env):
    repo, store, service = env
    record = await _submit(service)
    assert await make_worker(repo, store).run_once(record.id) is True
    out = await service.get(7, record.id)
    assert out.status == "ready"
    assert out.report.kind == "interest" and out.report.score == 75 and out.report.shares is None
    assert out.report.explanation == "상대가 먼저 약속을 제안했어요"
    assert [h.keyword for h in out.hints] == ["성수동 디저트"]


async def test_worker_completes_dispute(env):
    repo, store, service = env
    record = await _submit(service, read_sample(DISPUTE_FILE), "dispute")
    await make_worker(repo, store).run_once()
    out = await service.get(7, record.id)
    assert out.report.shares == [57, 43] and out.report.score is None
    assert out.hints[0].kind == "gift"


async def test_worker_reads_capture(env):
    repo, store, service = env
    record = await _submit(service, read_sample(PROMISE_CAPTURE))
    await make_worker(repo, store).run_once()
    assert (await service.get(7, record.id)).status == "ready"


@pytest.mark.parametrize(
    ("data", "code"),
    [
        ("[가가] [오후 1:00] 하나\n[나나] [오후 1:01] 둘\n".encode(), "INSUFFICIENT_DATA"),
        (b"\x89PNG\r\n\x1a\nblurry", "UNREADABLE_CAPTURE"),
        (
            "".join(f"[{n}] [오후 1:0{i}] 말{i}\n" for i, n in enumerate(["가가", "나나", "다다", "가가"])).encode(),
            "GROUP_CHAT_UNSUPPORTED",
        ),
    ],
)
async def test_p04_failures_have_code_and_no_score(env, data, code):
    repo, store, service = env
    record = await _submit(service, data)
    await make_worker(repo, store).run_once()
    out = await service.get(7, record.id)
    assert out.status == "failed" and out.code == code
    assert out.report is None and record.id not in repo.results


async def test_transient_ai_error_is_retried(env):
    repo, store, service = env
    record = await _submit(service)
    worker = make_worker(repo, store, FlakyModel(failures=1))
    await worker.run_once()
    assert repo.status(record.id) == "queued"
    await worker.run_once()
    assert repo.status(record.id) == "ready"
    assert repo.rows[record.id]["attempts"] == 2


async def test_ai_error_until_max_attempts_fails(env):
    repo, store, service = env
    record = await _submit(service)
    worker = make_worker(repo, store, FlakyModel(failures=99), max_attempts=3)
    assert await worker.drain() == 3
    out = await service.get(7, record.id)
    assert out.status == "failed" and out.code == "AI_UNAVAILABLE"


async def test_missing_original_retries_then_fails(env):
    repo, store, service = env
    record = await _submit(service)
    store.objects.clear()
    await make_worker(repo, store, max_attempts=1).run_once()
    assert (await service.get(7, record.id)).code == "STORAGE_UNAVAILABLE"


async def test_expired_lease_is_reclaimed_and_old_result_dropped(env):
    repo, store, service = env
    record = await _submit(service)
    first = await repo.claim(None, lease_seconds=10)
    repo.clock.advance(11)
    second = await repo.claim(None, lease_seconds=10)
    assert second.id == first.id and second.attempts == 2
    from app.analysis.pipeline import analyze
    from app.analysis.ai import RuleBasedModel, HashingEmbedder
    from app.analysis.kakao import decode_export, parse_kakao_text

    outcome = await analyze(parse_kakao_text(decode_export(TXT)), "interest", RuleBasedModel(), HashingEmbedder())
    assert await repo.complete(first, outcome) is False
    assert await repo.complete(second, outcome) is True


async def test_too_many_reclaims_end_as_timeout(env):
    repo, store, service = env
    record = await _submit(service)
    for _ in range(3):
        await repo.claim(None, lease_seconds=1)
        repo.clock.advance(2)
    await make_worker(repo, store, max_attempts=3).run_once()
    assert (await service.get(7, record.id)).code == "PROCESSING_TIMEOUT"


async def test_run_once_without_work_and_specific_id(env):
    repo, store, service = env
    worker = make_worker(repo, store)
    assert await worker.run_once() is False
    a = await _submit(service)
    b = await _submit(service)
    await worker.run_once(b.id)
    assert repo.status(a.id) == "queued" and repo.status(b.id) == "ready"
    assert await worker.drain() == 1


async def test_t10_delete_during_processing_never_resurrects(env):
    repo, store, service = env
    record = await _submit(service)
    claim = await repo.claim(record.id, lease_seconds=60)
    await service.delete(7, record.id)
    from app.analysis.pipeline import analyze
    from app.analysis.ai import RuleBasedModel, HashingEmbedder
    from app.analysis.kakao import decode_export, parse_kakao_text

    outcome = await analyze(parse_kakao_text(decode_export(TXT)), "interest", RuleBasedModel(), HashingEmbedder())
    assert await repo.complete(claim, outcome) is False
    with pytest.raises(AnalysisNotFound):
        await service.get(7, record.id)
    with pytest.raises(AnalysisNotFound):
        await get_summary(7, record.id, repo=repo)
    assert await make_worker(repo, store).cleanup_once() == 1
    assert repo.rows == {} and store.objects == {}


async def test_t10_deleted_ready_analysis_blocks_summary_and_search(env):
    repo, store, service = env
    record = await _submit(service)
    await make_worker(repo, store).run_once()
    assert (await get_summary(7, record.id, repo=repo)).summary
    await service.delete(7, record.id)
    with pytest.raises(AnalysisNotFound):
        await get_summary(7, record.id, repo=repo)
    with pytest.raises(AnalysisNotFound):
        await search_conversation(7, record.id, "토요일", repo=repo)


async def test_t10_counsel_cannot_reconnect_deleted_analysis(env, monkeypatch):
    from app.counsel.service import read_summary
    from app.counsel.store import CounselError

    repo, store, service = env
    monkeypatch.setattr(public, "_default_repo", lambda: repo)
    record = await _submit(service)
    await make_worker(repo, store).run_once()
    assert await read_summary(7, record.id)
    await service.delete(7, record.id)
    with pytest.raises(CounselError) as caught:
        await read_summary(7, record.id)
    assert (caught.value.status, caught.value.code) == (404, "ANALYSIS_NOT_FOUND")


async def test_cleanup_calls_counsel_detacher_before_storage(env):
    repo, store, service = env
    record = await _submit(service)
    order = []

    async def detach(owner_id, analysis_id):
        order.append(("detach", owner_id, analysis_id, record.object_key in store.objects))

    await service.delete(7, record.id)
    await make_worker(repo, store, detach_counsel=detach).cleanup_once()
    assert order == [("detach", 7, record.id, True)]


async def test_cleanup_failure_keeps_deleting_row_for_retry(env):
    repo, store, service = env
    record = await _submit(service)
    await service.delete(7, record.id)
    store.fail_delete = True
    worker = make_worker(repo, store)
    assert await worker.cleanup_once() == 0
    assert repo.status(record.id) == "deleting"
    with pytest.raises(AnalysisNotFound):
        await service.get(7, record.id)
    store.fail_delete = False
    assert await worker.cleanup_once() == 1


async def test_counsel_detacher_failure_is_retried(env):
    repo, store, service = env
    record = await _submit(service)
    await service.delete(7, record.id)

    async def broken(owner_id, analysis_id):
        raise RuntimeError("redis down")

    assert await make_worker(repo, store, detach_counsel=broken).cleanup_once() == 0
    assert record.object_key in store.objects


async def test_delete_unknown_or_other_owner(env):
    repo, store, service = env
    record = await _submit(service)
    with pytest.raises(AnalysisNotFound):
        await service.delete(8, record.id)
    with pytest.raises(AnalysisNotFound):
        await service.delete(7, uuid4())
    assert repo.status(record.id) == "queued"


async def test_get_summary_states(env):
    repo, store, service = env
    record = await _submit(service)
    with pytest.raises(AnalysisNotReady):
        await get_summary(7, record.id, repo=repo)
    with pytest.raises(AnalysisNotFound):
        await get_summary(8, record.id, repo=repo)
    with pytest.raises(AnalysisNotFound):
        await get_summary(7, uuid4(), repo=repo)
    await make_worker(repo, store).run_once()
    summary = await get_summary(7, record.id, repo=repo)
    assert summary.analysis_id == record.id and "토요일" in summary.summary


async def test_get_summary_of_failed_analysis_is_not_ready(env):
    repo, store, service = env
    record = await _submit(service, b"\x89PNG\r\n\x1a\nblurry")
    await make_worker(repo, store).run_once()
    with pytest.raises(AnalysisNotReady):
        await get_summary(7, record.id, repo=repo)


async def test_search_finds_promise_sentence_only_for_owner(env):
    repo, store, service = env
    record = await _submit(service)
    await make_worker(repo, store).run_once()
    hits = await search_conversation(7, record.id, PROMISE_SEARCH_QUERY, limit=1, repo=repo)
    assert PROMISE_SEARCH_SENTENCE in hits[0].content
    with pytest.raises(AnalysisNotFound):
        await search_conversation(9, record.id, PROMISE_SEARCH_QUERY, repo=repo)


async def test_worker_log_has_no_conversation_text(env, caplog):
    repo, store, service = env
    await _submit(service)
    with caplog.at_level(logging.INFO, logger="app.analysis"):
        await make_worker(repo, store).run_once()
    text = caplog.text
    assert "code=OK" in text
    assert "성수" not in text and "민준" not in text


class _Msg:
    def __init__(self, sender_id, text):
        self.sender_id, self.text = sender_id, text


async def test_judge_for_chat_room_messages():
    messages = [
        _Msg(7, "어디야? 12시에 보기로 했잖아"),
        {"sender_id": 8, "text": "점심쯤이라 2시인 줄 알았어"},
        _Msg(7, "왜 맨날 늦어"),
        _Msg(8, "미안해"),
    ]
    text = await judge(7, messages)
    first_line, shares, notice = text.split("\n")
    assert first_line == "약속 시간을 서로 다르게 이해했어요"
    a, b = (int(part.split()[-1].rstrip("%")) for part in shares.split(" · "))
    assert a + b == 100 and shares.startswith("첫 번째 화자")
    assert notice == JUDGE_NOTICE


@pytest.mark.parametrize(
    "messages",
    [[], [_Msg(7, "혼자 말")], [_Msg(7, "a"), _Msg(7, "b")], [_Msg(7, "a"), _Msg(8, "  ")]],
)
async def test_judge_needs_both_sides(messages):
    assert await judge(7, messages) == NOT_ENOUGH_FOR_JUDGE


async def test_judge_propagates_ai_outage():
    with pytest.raises(AiUnavailable):
        await judge(7, [_Msg(7, "a"), _Msg(8, "b")], model=FlakyModel(failures=1))


def test_public_functions_are_importable_by_contract_names():
    assert {"get_summary", "judge", "search_conversation"} <= set(dir(public))
