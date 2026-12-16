"""판독 접수 · 조회 · 삭제 규칙."""
from uuid import UUID, uuid4

from . import settings
from .capture import sniff_image
from .errors import AnalysisNotFound, EmptyFile, FileTooLarge, StorageUnavailable, UnsupportedFile
from .kakao import looks_like_kakao_text
from .repository import AnalysisRecord, AnalysisRepository
from .schemas import AnalysisOut, Clue, Hint, Report
from .storage import ObjectStorage

_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}


def detect_source(data: bytes) -> tuple[str, str]:
    """(source_type, content_type). 미지원이면 예외."""
    if not data:
        raise EmptyFile("empty file")
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise FileTooLarge("file too large")
    mime = sniff_image(data)
    if mime:
        return "image", mime
    if looks_like_kakao_text(data):
        return "txt", "text/plain; charset=utf-8"
    raise UnsupportedFile("unsupported file")


class AnalysisService:
    def __init__(self, repo: AnalysisRepository, storage: ObjectStorage) -> None:
        self.repo = repo
        self.storage = storage

    async def submit(self, actor_id: int, kind: str, data: bytes, trace_id: str) -> AnalysisRecord:
        """원본 저장 후 queued 작업 생성."""
        source_type, content_type = detect_source(data)
        analysis_id = uuid4()
        ext = _EXT.get(content_type, "txt")
        object_key = f"{actor_id}/{analysis_id}.{ext}"
        await self.storage.put(object_key, data, content_type)
        try:
            return await self.repo.create(
                analysis_id=analysis_id, owner_id=actor_id, kind=kind,
                source_type=source_type, object_key=object_key, trace_id=trace_id,
            )
        except Exception:
            try:
                await self.storage.delete(object_key)
            except StorageUnavailable:
                pass
            raise

    async def get(self, actor_id: int, analysis_id: UUID) -> AnalysisOut:
        """소유자 조회. 삭제 중은 없는 것으로."""
        record = await self.repo.get(actor_id, analysis_id)
        if record is None or record.status == "deleting":
            raise AnalysisNotFound("analysis not found")
        if record.status == "failed":
            return AnalysisOut(id=record.id, status="failed", code=record.error_code)
        if record.status != "ready":
            return AnalysisOut(id=record.id, status=record.status)
        result = await self.repo.get_result(analysis_id)
        if result is None:
            raise AnalysisNotFound("analysis result missing")
        report = Report(
            kind=record.kind,
            explanation=result.explanation,
            score=result.score,
            shares=list(result.shares) if result.shares else None,
            clues=[Clue.model_validate(c) for c in result.clues],
            stats=result.stats,
        )
        hints = [Hint.model_validate(h) for h in result.hints]
        return AnalysisOut(id=record.id, status="ready", report=report, hints=hints)

    async def delete(self, actor_id: int, analysis_id: UUID) -> AnalysisRecord:
        """즉시 조회 차단 (deleting)."""
        record = await self.repo.mark_deleting(actor_id, analysis_id)
        if record is None:
            raise AnalysisNotFound("analysis not found")
        return record
