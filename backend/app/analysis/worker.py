"""판독 작업자. 실행: python -m app.analysis.worker"""
import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from uuid import UUID

from . import settings
from .ai import AnalysisModel, Embedder, default_embedder, default_model
from .capture import CaptureReader, default_capture_reader, sniff_image
from .cpu import offload
from .errors import AiUnavailable, AnalysisFailure, StorageUnavailable, UnsupportedFile
from .kakao import decode_export, parse_kakao_text
from .pipeline import analyze
from .repository import AnalysisRepository, Claim, SqlAlchemyAnalysisRepository
from .storage import ObjectStorage, default_storage

logger = logging.getLogger("app.analysis")

# A 의 정리 함수 자리 (W5A). 연결 상담을 무효화하고 끝나면 반환한다.
CounselDetacher = Callable[[int, UUID], Awaitable[None]]


async def no_counsel_link(owner_id: int, analysis_id: UUID) -> None:
    """A 연동 전 기본값."""
    return None



def _parse_text(data: bytes):
    """저장된 텍스트 → 대화."""
    text = decode_export(data)
    if text is None:
        raise UnsupportedFile("stored text broken")
    return parse_kakao_text(text)

class AnalysisWorker:
    def __init__(
        self,
        repo: AnalysisRepository,
        storage: ObjectStorage,
        model: AnalysisModel,
        embedder: Embedder,
        capture_reader: CaptureReader,
        detach_counsel: CounselDetacher = no_counsel_link,
        lease_seconds: float = settings.LEASE_SECONDS,
        max_attempts: int = settings.MAX_ATTEMPTS,
    ) -> None:
        self.repo = repo
        self.storage = storage
        self.model = model
        self.embedder = embedder
        self.capture_reader = capture_reader
        self.detach_counsel = detach_counsel
        self.lease_seconds = lease_seconds
        self.max_attempts = max_attempts

    async def _conversation(self, claim: Claim, data: bytes):
        if claim.source_type == "image":
            mime = sniff_image(data)
            if mime is None:
                raise UnsupportedFile("stored image broken")
            return await self.capture_reader.read(data, mime)
        return await offload(_parse_text, data)

    async def run_once(self, analysis_id: UUID | None = None) -> bool:
        """작업 하나 처리. 잡은 게 없으면 False."""
        claim = await self.repo.claim(analysis_id, self.lease_seconds)
        if claim is None:
            return False
        started = time.perf_counter()
        code = "OK"
        try:
            if claim.attempts > self.max_attempts:
                code = "PROCESSING_TIMEOUT"
                await self.repo.fail(claim, code)
                return True
            data = await self.storage.get(claim.object_key)
            conv = await self._conversation(claim, data)
            outcome = await analyze(conv, claim.kind, self.model, self.embedder)
        except AnalysisFailure as exc:
            code = exc.code
            await self.repo.fail(claim, code)
        except UnsupportedFile:
            code = "UNSUPPORTED_FILE"
            await self.repo.fail(claim, code)
        except Exception as exc:  # 일시 장애 · 예상 못 한 오류는 재시도
            code = exc.code if isinstance(exc, (AiUnavailable, StorageUnavailable)) else "PROCESSING_FAILED"
            if claim.attempts >= self.max_attempts:
                await self.repo.fail(claim, code)
            else:
                await self.repo.release(claim)
                code = f"RETRY_{code}"
        else:
            if not await self.repo.complete(claim, outcome):
                code = "LEASE_LOST"
        finally:
            logger.info(
                "module=analysis analysis_id=%s attempt=%s code=%s elapsed_ms=%.2f",
                claim.id, claim.attempts, code, (time.perf_counter() - started) * 1000,
            )
        return True

    async def cleanup_once(self, limit: int = 20) -> int:
        """deleting 행 정리. 정리한 수."""
        done = 0
        for record in await self.repo.list_deleting(limit):
            try:
                await self.detach_counsel(record.owner_id, record.id)
                await self.storage.delete(record.object_key)
            except Exception:
                logger.warning("module=analysis analysis_id=%s code=CLEANUP_RETRY", record.id)
                continue
            if await self.repo.purge(record.id):
                done += 1
        return done

    async def drain(self) -> int:
        """대기 작업을 모두 처리."""
        count = 0
        while await self.run_once():
            count += 1
        return count

    async def run_forever(self, poll_seconds: float = settings.WORKER_POLL_SECONDS) -> None:
        """계속 돌기."""
        while True:
            try:
                await self.cleanup_once()
                if not await self.run_once():
                    await asyncio.sleep(poll_seconds)
            except Exception:
                logger.exception("module=analysis code=WORKER_LOOP_ERROR")
                await asyncio.sleep(poll_seconds)


def default_worker(repo: AnalysisRepository | None = None) -> AnalysisWorker:
    """설정대로 만든 작업자."""
    from app.counsel.store import detach_counsel

    if repo is None:
        from app.db import SessionLocal

        repo = SqlAlchemyAnalysisRepository(SessionLocal)
    return AnalysisWorker(
        repo=repo,
        storage=default_storage(),
        model=default_model(),
        embedder=default_embedder(),
        capture_reader=default_capture_reader(),
        detach_counsel=detach_counsel,
    )


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(default_worker().run_forever())


if __name__ == "__main__":
    main()
