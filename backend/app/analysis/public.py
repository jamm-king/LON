"""다른 모듈이 부르는 B 공개 함수 (docs/contracts.md).

A: get_summary, search_conversation / C: judge
"""
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from .ai import AnalysisModel, Embedder, default_embedder, default_model
from .errors import AnalysisNotFound, AnalysisNotReady
from .kakao import Conversation, Utterance
from .masking import labeled_lines, speaker_labels
from .repository import AnalysisRecord, AnalysisRepository
from .schemas import ChunkHit, KatalkSummarySchema
from .stats import compute_stats

NOT_ENOUGH_FOR_JUDGE = "두 사람의 메시지를 함께 골라 주세요. 한쪽 말만으로는 판단하지 않아요."
JUDGE_NOTICE = "고른 메시지만 보고 AI가 추정한 결과예요."


def _default_repo() -> AnalysisRepository:
    from app.db import SessionLocal

    from .repository import SqlAlchemyAnalysisRepository

    return SqlAlchemyAnalysisRepository(SessionLocal)


async def _ready_record(repo: AnalysisRepository, actor_id: int, analysis_id: UUID) -> AnalysisRecord:
    record = await repo.get(actor_id, analysis_id)
    if record is None or record.status == "deleting":
        raise AnalysisNotFound("analysis not found")
    if record.status != "ready":
        raise AnalysisNotReady("analysis not ready")
    return record


async def get_summary(
    actor_id: int, analysis_id: UUID, repo: AnalysisRepository | None = None,
) -> KatalkSummarySchema:
    """상담 초기 맥락. 미완료 409, 없거나 삭제 404."""
    repo = repo or _default_repo()
    await _ready_record(repo, actor_id, analysis_id)
    result = await repo.get_result(analysis_id)
    if result is None:
        raise AnalysisNotFound("analysis result missing")
    return KatalkSummarySchema(analysis_id=analysis_id, summary=result.summary)


async def search_conversation(
    actor_id: int,
    analysis_id: UUID,
    query: str,
    limit: int = 3,
    repo: AnalysisRepository | None = None,
    embedder: Embedder | None = None,
) -> list[ChunkHit]:
    """원문 관련 구간 찾기 (B-04)."""
    repo = repo or _default_repo()
    embedder = embedder or default_embedder()
    await _ready_record(repo, actor_id, analysis_id)
    vector = (await embedder.embed([query]))[0]
    return await repo.search(actor_id, analysis_id, vector, embedder.model_key, limit)


def _field(message: Any, name: str) -> Any:
    if isinstance(message, Mapping):
        return message[name]
    return getattr(message, name)


async def judge(
    actor_id: int, messages: Sequence[Any], model: AnalysisModel | None = None,
) -> str:
    """채팅방 다툼 판독 → 표시용 글. AI 장애는 AiUnavailable."""
    model = model or default_model()
    utterances = [
        Utterance(str(_field(m, "sender_id")), str(_field(m, "text")).strip())
        for m in messages
        if str(_field(m, "text")).strip()
    ]
    conv = Conversation(utterances)
    if len(conv.speakers) != 2 or len(conv.utterances) < 2:
        return NOT_ENOUGH_FOR_JUDGE
    labels = speaker_labels(conv, "order")
    result = await model.judge_dispute(labeled_lines(conv, labels), compute_stats(conv, labels))
    first, second = result.shares
    return f"{result.explanation}\n첫 번째 화자 {first}% · 두 번째 화자 {second}%\n{JUDGE_NOTICE}"
