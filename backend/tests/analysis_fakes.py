"""판독 테스트용 가짜 저장소 · 저장소 · 모델."""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.analysis.ai import HashingEmbedder, RuleBasedModel, cosine_distance
from app.analysis.capture import SampleCaptureReader
from app.analysis.errors import AiUnavailable, StorageUnavailable
from app.analysis.pipeline import Outcome
from app.analysis.repository import AnalysisRecord, Claim, StoredResult
from app.analysis.schemas import ChunkHit
from app.analysis.worker import AnalysisWorker


class Clock:
    """앞으로 감을 수 있는 시계."""

    def __init__(self) -> None:
        self.now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class InMemoryAnalysisRepository:
    """SqlAlchemyAnalysisRepository 와 같은 규칙의 메모리 판."""

    def __init__(self, clock: Clock | None = None) -> None:
        self.clock = clock or Clock()
        self.rows: dict[UUID, dict] = {}
        self.results: dict[UUID, StoredResult] = {}
        self.chunks: dict[UUID, list] = {}
        self.fail_create = False
        self._order = 0

    def _record(self, row: dict) -> AnalysisRecord:
        return AnalysisRecord(
            row["id"], row["owner_id"], row["kind"], row["source_type"], row["object_key"],
            row["status"], row["attempts"], row["error_code"], row["trace_id"],
        )

    async def create(self, *, analysis_id, owner_id, kind, source_type, object_key, trace_id):
        if self.fail_create:
            raise RuntimeError("db down")
        self._order += 1
        self.rows[analysis_id] = dict(
            id=analysis_id, owner_id=owner_id, kind=kind, source_type=source_type,
            object_key=object_key, status="queued", attempts=0, error_code=None,
            trace_id=trace_id, lease_token=None, lease_until=None, order=self._order,
        )
        return self._record(self.rows[analysis_id])

    async def get(self, owner_id: int, analysis_id: UUID):
        row = self.rows.get(analysis_id)
        if row is None or row["owner_id"] != owner_id:
            return None
        return self._record(row)

    async def get_result(self, analysis_id: UUID):
        return self.results.get(analysis_id)

    async def claim(self, analysis_id, lease_seconds):
        now = self.clock.now
        ready = [
            r for r in sorted(self.rows.values(), key=lambda r: r["order"])
            if (r["status"] == "queued" or (r["status"] == "processing" and r["lease_until"] < now))
            and (analysis_id is None or r["id"] == analysis_id)
        ]
        if not ready:
            return None
        row = ready[0]
        row.update(
            status="processing", attempts=row["attempts"] + 1, lease_token=uuid.uuid4(),
            lease_until=now + timedelta(seconds=lease_seconds),
        )
        return Claim(
            row["id"], row["owner_id"], row["kind"], row["source_type"], row["object_key"],
            row["lease_token"], row["attempts"],
        )

    def _held(self, claim: Claim, fresh: bool) -> dict | None:
        row = self.rows.get(claim.id)
        if row is None or row["status"] != "processing" or row["lease_token"] != claim.lease_token:
            return None
        if fresh and row["lease_until"] <= self.clock.now:
            return None
        return row

    async def complete(self, claim: Claim, outcome: Outcome) -> bool:
        row = self._held(claim, fresh=True)
        if row is None:
            return False
        if outcome.shares is not None:
            assert sum(outcome.shares) == 100 and outcome.score is None
        else:
            assert outcome.score is not None and 0 <= outcome.score <= 100
        assert outcome.summary.strip()
        row.update(status="ready", lease_token=None, lease_until=None)
        self.results[claim.id] = StoredResult(
            summary=outcome.summary,
            explanation=outcome.explanation,
            score=outcome.score,
            shares=outcome.shares,
            stats=outcome.stats,
            clues=[c.model_dump() for c in outcome.clues],
            hints=[h.model_dump() for h in outcome.hints],
        )
        self.chunks[claim.id] = list(outcome.chunks)
        return True

    async def fail(self, claim: Claim, code: str) -> bool:
        row = self._held(claim, fresh=False)
        if row is None:
            return False
        row.update(status="failed", error_code=code, lease_token=None, lease_until=None)
        return True

    async def release(self, claim: Claim) -> bool:
        row = self._held(claim, fresh=False)
        if row is None:
            return False
        row.update(status="queued", lease_token=None, lease_until=None)
        return True

    async def mark_deleting(self, owner_id: int, analysis_id: UUID):
        row = self.rows.get(analysis_id)
        if row is None or row["owner_id"] != owner_id:
            return None
        row.update(status="deleting", lease_token=None, lease_until=None, error_code=None)
        return self._record(row)

    async def list_deleting(self, limit: int):
        return [self._record(r) for r in self.rows.values() if r["status"] == "deleting"][:limit]

    async def purge(self, analysis_id: UUID) -> bool:
        row = self.rows.get(analysis_id)
        if row is None or row["status"] != "deleting":
            return False
        del self.rows[analysis_id]
        self.results.pop(analysis_id, None)
        self.chunks.pop(analysis_id, None)
        return True

    async def search(self, owner_id, analysis_id, vector, model_key, limit):
        row = self.rows.get(analysis_id)
        if row is None or row["owner_id"] != owner_id or row["status"] != "ready":
            return []
        hits = [
            ChunkHit(ordinal=c.ordinal, content=c.content, distance=cosine_distance(c.embedding, vector))
            for c in self.chunks.get(analysis_id, [])
            if c.model_key == model_key
        ]
        return sorted(hits, key=lambda h: h.distance)[:limit]

    def status(self, analysis_id: UUID) -> str | None:
        row = self.rows.get(analysis_id)
        return row["status"] if row else None


class MemoryStorage:
    """메모리 원본 저장소."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.fail_put = False
        self.fail_delete = False
        self.deleted: list[str] = []

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        if self.fail_put:
            raise StorageUnavailable("put")
        self.objects[key] = data

    async def get(self, key: str) -> bytes:
        if key not in self.objects:
            raise StorageUnavailable("missing")
        return self.objects[key]

    async def delete(self, key: str) -> None:
        if self.fail_delete:
            raise StorageUnavailable("delete")
        self.objects.pop(key, None)
        self.deleted.append(key)


class FlakyModel(RuleBasedModel):
    """앞 n 번은 AI 장애."""

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    async def _maybe_fail(self) -> None:
        self.calls += 1
        if self.calls <= self.failures:
            raise AiUnavailable("flaky")

    async def interpret_interest(self, lines, stats):
        await self._maybe_fail()
        return await super().interpret_interest(lines, stats)

    async def judge_dispute(self, lines, stats):
        await self._maybe_fail()
        return await super().judge_dispute(lines, stats)


class SlowModel(RuleBasedModel):
    """지연 모델."""

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds

    async def interpret_interest(self, lines, stats):
        await asyncio.sleep(self.seconds)
        return await super().interpret_interest(lines, stats)


def make_worker(repo, storage, model=None, **kwargs) -> AnalysisWorker:
    """테스트 작업자."""
    return AnalysisWorker(
        repo=repo,
        storage=storage,
        model=model or RuleBasedModel(),
        embedder=HashingEmbedder(),
        capture_reader=SampleCaptureReader(),
        **kwargs,
    )


__all__ = [
    "Clock", "FlakyModel", "InMemoryAnalysisRepository", "MemoryStorage", "SlowModel",
    "make_worker",
]
