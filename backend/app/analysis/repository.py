"""판독 저장소. 상태 전이는 docs/states.md 판독 작업을 따른다."""
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol
from uuid import UUID

from pgvector import Vector as PgVector
from pgvector.sqlalchemy import Vector
from sqlalchemy import Text, and_, cast, delete, func, literal, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .models import Analysis, AnalysisChunk, AnalysisReport, AnalysisSummary
from .pipeline import Outcome
from .schemas import ChunkHit


@dataclass(frozen=True)
class AnalysisRecord:
    id: UUID
    owner_id: int
    kind: str
    source_type: str
    object_key: str
    status: str
    attempts: int
    error_code: str | None
    trace_id: str


@dataclass(frozen=True)
class Claim:
    id: UUID
    owner_id: int
    kind: str
    source_type: str
    object_key: str
    lease_token: UUID
    attempts: int


@dataclass(frozen=True)
class StoredResult:
    summary: str
    explanation: str
    score: int | None
    shares: tuple[int, int] | None
    stats: dict
    clues: list[dict]
    hints: list[dict]


class AnalysisRepository(Protocol):
    async def create(
        self, *, analysis_id: UUID, owner_id: int, kind: str, source_type: str,
        object_key: str, trace_id: str,
    ) -> AnalysisRecord: ...

    async def get(self, owner_id: int, analysis_id: UUID) -> AnalysisRecord | None: ...

    async def get_result(self, analysis_id: UUID) -> StoredResult | None: ...

    async def claim(self, analysis_id: UUID | None, lease_seconds: float) -> Claim | None: ...

    async def complete(self, claim: Claim, outcome: Outcome) -> bool: ...

    async def fail(self, claim: Claim, code: str) -> bool: ...

    async def release(self, claim: Claim) -> bool: ...

    async def mark_deleting(self, owner_id: int, analysis_id: UUID) -> AnalysisRecord | None: ...

    async def list_deleting(self, limit: int) -> list[AnalysisRecord]: ...

    async def purge(self, analysis_id: UUID) -> bool: ...

    async def search(
        self, owner_id: int, analysis_id: UUID, vector: list[float], model_key: str, limit: int,
    ) -> list[ChunkHit]: ...


_RECORD_COLS = (
    Analysis.id, Analysis.owner_id, Analysis.kind, Analysis.source_type, Analysis.object_key,
    Analysis.status, Analysis.attempts, Analysis.error_code, Analysis.trace_id,
)


def _record(row) -> AnalysisRecord:
    return AnalysisRecord(*row)


class _LeaseLost(Exception):
    pass


def _vector(values: list[float]):
    """글자로 넘겨 DB 에서 vector 로 변환 (asyncpg 코덱 등록 불필요)."""
    return cast(literal(PgVector._to_db(values), Text), Vector())


CHUNK_BATCH = 500  # 한 번에 넣는 검색 구간 수. 한 INSERT 의 값 32,767개 제한을 넘지 않게
_CHUNK_INSERT = text(
    "INSERT INTO analysis_chunks (analysis_id, ordinal, content, embedding, model_key) "
    "VALUES (:analysis_id, :ordinal, :content, CAST(:embedding AS vector), :model_key)"
)


class SqlAlchemyAnalysisRepository:
    """PostgreSQL 판독 저장소. 호출마다 새 세션."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def create(
        self, *, analysis_id: UUID, owner_id: int, kind: str, source_type: str,
        object_key: str, trace_id: str,
    ) -> AnalysisRecord:
        async with self._sessions() as s, s.begin():
            s.add(Analysis(
                id=analysis_id, owner_id=owner_id, kind=kind, source_type=source_type,
                object_key=object_key, trace_id=trace_id,
            ))
        return AnalysisRecord(
            analysis_id, owner_id, kind, source_type, object_key, "queued", 0, None, trace_id
        )

    async def get(self, owner_id: int, analysis_id: UUID) -> AnalysisRecord | None:
        async with self._sessions() as s:
            row = (await s.execute(
                select(*_RECORD_COLS).where(
                    Analysis.id == analysis_id, Analysis.owner_id == owner_id
                )
            )).first()
        return _record(row) if row else None

    async def get_result(self, analysis_id: UUID) -> StoredResult | None:
        async with self._sessions() as s:
            summary = await s.get(AnalysisSummary, analysis_id)
            report = await s.get(AnalysisReport, analysis_id)
        if summary is None or report is None:
            return None
        shares = None
        if report.first_share is not None and report.second_share is not None:
            shares = (report.first_share, report.second_share)
        return StoredResult(
            summary=summary.summary,
            explanation=report.explanation,
            score=int(report.score) if report.score is not None else None,
            shares=shares,
            stats=report.stats,
            clues=report.clues,
            hints=report.hints,
        )

    async def claim(self, analysis_id: UUID | None, lease_seconds: float) -> Claim | None:
        pick = (
            select(Analysis.id)
            .where(or_(
                Analysis.status == "queued",
                and_(Analysis.status == "processing", Analysis.lease_until < func.now()),
            ))
            .order_by(Analysis.created_at, Analysis.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if analysis_id is not None:
            pick = pick.where(Analysis.id == analysis_id)
        token = uuid.uuid4()
        stmt = (
            update(Analysis)
            .where(Analysis.id == pick.scalar_subquery())
            .values(
                status="processing",
                attempts=Analysis.attempts + 1,
                lease_token=token,
                lease_until=func.now() + timedelta(seconds=lease_seconds),
                updated_at=func.now(),
            )
            .returning(
                Analysis.id, Analysis.owner_id, Analysis.kind, Analysis.source_type,
                Analysis.object_key, Analysis.lease_token, Analysis.attempts,
            )
        )
        async with self._sessions() as s, s.begin():
            row = (await s.execute(stmt)).first()
        return Claim(*row) if row else None

    def _held(self, claim: Claim, *, fresh: bool):
        cond = [
            Analysis.id == claim.id,
            Analysis.status == "processing",
            Analysis.lease_token == claim.lease_token,
        ]
        if fresh:
            cond.append(Analysis.lease_until > func.now())
        return cond

    async def complete(self, claim: Claim, outcome: Outcome) -> bool:
        try:
            async with self._sessions() as s, s.begin():
                res = await s.execute(
                    update(Analysis)
                    .where(*self._held(claim, fresh=True))
                    .values(status="ready", lease_token=None, lease_until=None, updated_at=func.now())
                )
                if res.rowcount != 1:
                    raise _LeaseLost()
                s.add(AnalysisSummary(analysis_id=claim.id, summary=outcome.summary))
                for start in range(0, len(outcome.chunks), CHUNK_BATCH):
                    await s.execute(_CHUNK_INSERT, [
                        dict(
                            analysis_id=claim.id, ordinal=c.ordinal, content=c.content,
                            embedding=PgVector._to_db(c.embedding), model_key=c.model_key,
                        )
                        for c in outcome.chunks[start:start + CHUNK_BATCH]
                    ])
                s.add(AnalysisReport(
                    analysis_id=claim.id,
                    explanation=outcome.explanation,
                    score=outcome.score,
                    first_share=outcome.shares[0] if outcome.shares else None,
                    second_share=outcome.shares[1] if outcome.shares else None,
                    stats=outcome.stats,
                    clues=[c.model_dump() for c in outcome.clues],
                    hints=[h.model_dump() for h in outcome.hints],
                ))
        except _LeaseLost:
            return False
        return True

    async def _finish(self, claim: Claim, **values) -> bool:
        async with self._sessions() as s, s.begin():
            res = await s.execute(
                update(Analysis)
                .where(*self._held(claim, fresh=False))
                .values(lease_token=None, lease_until=None, updated_at=func.now(), **values)
            )
        return res.rowcount == 1

    async def fail(self, claim: Claim, code: str) -> bool:
        return await self._finish(claim, status="failed", error_code=code)

    async def release(self, claim: Claim) -> bool:
        return await self._finish(claim, status="queued")

    async def mark_deleting(self, owner_id: int, analysis_id: UUID) -> AnalysisRecord | None:
        async with self._sessions() as s, s.begin():
            row = (await s.execute(
                update(Analysis)
                .where(Analysis.id == analysis_id, Analysis.owner_id == owner_id)
                .values(
                    status="deleting", lease_token=None, lease_until=None,
                    error_code=None, updated_at=func.now(),
                )
                .returning(*_RECORD_COLS)
            )).first()
        return _record(row) if row else None

    async def list_deleting(self, limit: int) -> list[AnalysisRecord]:
        async with self._sessions() as s:
            rows = (await s.execute(
                select(*_RECORD_COLS)
                .where(Analysis.status == "deleting")
                .order_by(Analysis.updated_at)
                .limit(limit)
            )).all()
        return [_record(r) for r in rows]

    async def purge(self, analysis_id: UUID) -> bool:
        async with self._sessions() as s, s.begin():
            res = await s.execute(
                delete(Analysis).where(Analysis.id == analysis_id, Analysis.status == "deleting")
            )
        return res.rowcount == 1

    async def search(
        self, owner_id: int, analysis_id: UUID, vector: list[float], model_key: str, limit: int,
    ) -> list[ChunkHit]:
        distance = AnalysisChunk.embedding.cosine_distance(_vector(vector)).label("distance")
        stmt = (
            select(AnalysisChunk.ordinal, AnalysisChunk.content, distance)
            .join(Analysis, Analysis.id == AnalysisChunk.analysis_id)
            .where(
                Analysis.id == analysis_id,
                Analysis.owner_id == owner_id,
                Analysis.status == "ready",
                AnalysisChunk.model_key == model_key,
            )
            .order_by(distance)
            .limit(limit)
        )
        async with self._sessions() as s:
            rows = (await s.execute(stmt)).all()
        return [ChunkHit(ordinal=r[0], content=r[1], distance=float(r[2])) for r in rows]
