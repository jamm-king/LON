"""PostgreSQL 판독 저장소 (RUN_DB_TESTS=1). 제약 · 선점 · 삭제 경합."""
import asyncio
from uuid import uuid4

import bcrypt
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.analysis.ai import HashingEmbedder, RuleBasedModel
from app.analysis.kakao import decode_export, parse_kakao_text
from app.analysis.models import AnalysisReport
from app.analysis.pipeline import analyze
from app.analysis.public import get_summary, search_conversation
from app.analysis.repository import SqlAlchemyAnalysisRepository
from app.analysis.samples import PROMISE_FILES, PROMISE_SEARCH_QUERY, PROMISE_SEARCH_SENTENCE, read_sample
from app.db import SessionLocal

pytestmark = pytest.mark.db


async def _ensure_users() -> None:
    pw = bcrypt.hashpw(b"lon-test-db", bcrypt.gensalt()).decode()
    async with SessionLocal() as s:
        for uid in (7, 9):
            await s.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, nickname) "
                    "VALUES (:id, :email, :pw, :nick) ON CONFLICT DO NOTHING"
                ),
                {"id": uid, "email": f"tester{uid}@example.com", "pw": pw, "nick": f"테스터{uid}"},
            )
        await s.commit()


async def _new(repo, owner=7):
    aid = uuid4()
    return await repo.create(
        analysis_id=aid, owner_id=owner, kind="interest", source_type="txt",
        object_key=f"{owner}/{aid}.txt", trace_id="t-db",
    )


async def _outcome():
    conv = parse_kakao_text(decode_export(read_sample(PROMISE_FILES[0])))
    return await analyze(conv, "interest", RuleBasedModel(), HashingEmbedder())


async def test_roundtrip_claim_complete_search_delete():
    await _ensure_users()
    repo = SqlAlchemyAnalysisRepository(SessionLocal)
    record = await _new(repo)
    claim = await repo.claim(record.id, 60)
    assert claim.id == record.id and claim.attempts == 1
    assert await repo.complete(claim, await _outcome()) is True
    result = await repo.get_result(record.id)
    assert result.score == 75 and result.hints[0]["keyword"] == "성수동 디저트"
    assert "토요일" in (await get_summary(7, record.id, repo=repo)).summary
    hits = await search_conversation(7, record.id, PROMISE_SEARCH_QUERY, limit=1, repo=repo)
    assert PROMISE_SEARCH_SENTENCE in hits[0].content
    assert await repo.search(9, record.id, [0.0] * 256, HashingEmbedder.model_key, 3) == []

    assert (await repo.mark_deleting(7, record.id)).status == "deleting"
    assert await repo.search(7, record.id, [0.0] * 256, HashingEmbedder.model_key, 3) == []
    assert await repo.purge(record.id) is True
    assert await repo.get(7, record.id) is None
    async with SessionLocal() as s:
        left = await s.scalar(text("SELECT count(*) FROM analysis_chunks WHERE analysis_id = :i"), {"i": record.id})
    assert left == 0


async def test_concurrent_claims_take_one_job_each():
    await _ensure_users()
    repo = SqlAlchemyAnalysisRepository(SessionLocal)
    record = await _new(repo)
    a, b = await asyncio.gather(repo.claim(record.id, 60), repo.claim(record.id, 60))
    assert [c is not None for c in (a, b)].count(True) == 1


async def test_delete_during_processing_blocks_completion():
    await _ensure_users()
    repo = SqlAlchemyAnalysisRepository(SessionLocal)
    record = await _new(repo)
    claim = await repo.claim(record.id, 60)
    await repo.mark_deleting(7, record.id)
    assert await repo.complete(claim, await _outcome()) is False
    assert await repo.get_result(record.id) is None
    assert await repo.purge(record.id) is True


async def test_expired_lease_cannot_complete():
    await _ensure_users()
    repo = SqlAlchemyAnalysisRepository(SessionLocal)
    record = await _new(repo)
    claim = await repo.claim(record.id, 0.001)
    await asyncio.sleep(0.05)
    assert await repo.complete(claim, await _outcome()) is False
    again = await repo.claim(record.id, 60)
    assert again.attempts == 2
    assert await repo.fail(again, "INSUFFICIENT_DATA") is True
    assert (await repo.get(7, record.id)).error_code == "INSUFFICIENT_DATA"


@pytest.mark.parametrize(
    "values",
    [
        dict(score=None, first_share=60, second_share=60),
        dict(score=50, first_share=50, second_share=50),
        dict(score=None, first_share=None, second_share=None),
        dict(score=101, first_share=None, second_share=None),
    ],
)
async def test_report_constraints_reject_bad_results(values):
    await _ensure_users()
    repo = SqlAlchemyAnalysisRepository(SessionLocal)
    record = await _new(repo)
    async with SessionLocal() as s:
        s.add(AnalysisReport(analysis_id=record.id, explanation="x", **values))
        with pytest.raises(IntegrityError):
            await s.commit()


async def test_lease_columns_required_while_processing():
    await _ensure_users()
    repo = SqlAlchemyAnalysisRepository(SessionLocal)
    record = await _new(repo)
    async with SessionLocal() as s:
        with pytest.raises(IntegrityError):
            await s.execute(text("UPDATE analyses SET status = 'processing' WHERE id = :i"), {"i": record.id})
            await s.commit()


async def test_t10_with_counsel_session_on_real_db_and_redis():
    """T10 B+A: 삭제 정리 뒤 상담 세션 무효 · 재연결 거부 (PostgreSQL + Redis)."""
    from app.analysis.service import AnalysisService
    from app.counsel.service import create_session, read_summary
    from app.counsel.store import Checkpoint, CounselError, detach_counsel, load_session
    from app.db import redis
    from tests.analysis_fakes import MemoryStorage, make_worker

    await _ensure_users()
    repo, store = SqlAlchemyAnalysisRepository(SessionLocal), MemoryStorage()
    service = AnalysisService(repo, store)
    worker = make_worker(repo, store, detach_counsel=detach_counsel)
    record = await service.submit(7, "interest", read_sample(PROMISE_FILES[0]), "t10-db")
    assert await worker.run_once(record.id) is True

    session = await create_session(7, "ppiyagi", record.id)
    key = Checkpoint(7, session.id).key
    assert await load_session(7, session.id) is not None and await redis.exists(key) == 1

    await service.delete(7, record.id)
    with pytest.raises(CounselError) as caught:
        await read_summary(7, record.id)
    assert (caught.value.status, caught.value.code) == (404, "ANALYSIS_NOT_FOUND")
    assert await worker.cleanup_once() >= 1

    assert await load_session(7, session.id) is None
    assert await redis.exists(key) == 0
    async with SessionLocal() as s:
        row = (await s.execute(
            text("SELECT analysis_id, invalidated_at FROM counsel_sessions WHERE id = :i"), {"i": session.id}
        )).one()
    assert row.analysis_id is None and row.invalidated_at is not None
    assert await repo.get(7, record.id) is None and store.objects == {}
    with pytest.raises(CounselError):
        await create_session(7, "ppiyagi", record.id)


async def test_complete_stores_more_chunks_than_one_insert_allows():
    """1MB 대화 (검색 구간 7천 개, 값 3만 5천 개)도 저장된다."""
    from dataclasses import replace

    from app.analysis.pipeline import ChunkDraft

    await _ensure_users()
    repo = SqlAlchemyAnalysisRepository(SessionLocal)
    record = await _new(repo)
    claim = await repo.claim(record.id, 60)
    base = await _outcome()
    vec = base.chunks[0].embedding
    many = [ChunkDraft(i, f"구간 {i}", vec, HashingEmbedder.model_key) for i in range(7018)]
    assert await repo.complete(claim, replace(base, chunks=many)) is True
    async with SessionLocal() as s:
        stored = await s.scalar(text("SELECT count(*) FROM analysis_chunks WHERE analysis_id = :i"), {"i": record.id})
    assert stored == 7018
    hits = await repo.search(7, record.id, vec, HashingEmbedder.model_key, 3)
    assert len(hits) == 3
