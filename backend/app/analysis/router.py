"""B 담당 · 업로드·파싱·판독. 경로는 docs/contracts.md 기준으로 /v1 아래에 추가한다."""
import asyncio
import logging
import time
import weakref
from collections.abc import Awaitable, Callable, Coroutine
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException

from app.auth import get_current_user
from app.models import User

from . import settings
from .errors import AnalysisError, FileTooLarge
from .repository import AnalysisRepository
from .schemas import AnalysisAccepted, AnalysisDeleted, AnalysisKind, AnalysisOut
from .service import AnalysisService
from .storage import ObjectStorage, default_storage
from .worker import AnalysisWorker, default_worker

logger = logging.getLogger("app.analysis")


def analysis_error(status_code: int, code: str, trace_id: str) -> JSONResponse:
    """{"code","trace_id"} 오류 본문."""
    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
    return JSONResponse(
        status_code=status_code, content={"code": code, "trace_id": trace_id}, headers=headers
    )


class AnalysisRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            trace_id = str(uuid4())
            request.state.trace_id = trace_id
            started = time.perf_counter()
            status_code, result_code = 500, "INTERNAL_ERROR"
            try:
                response = await handler(request)
                status_code, result_code = response.status_code, "OK"
                return response
            except RequestValidationError:
                status_code, result_code = 422, "INVALID_INPUT"
                return analysis_error(status_code, result_code, trace_id)
            except HTTPException as exc:
                if exc.status_code == 401 or (
                    exc.status_code == 403 and exc.detail == "Not authenticated"
                ):
                    status_code, result_code = 401, "UNAUTHENTICATED"
                    return analysis_error(status_code, result_code, trace_id)
                status_code, result_code = exc.status_code, "HTTP_ERROR"
                raise
            except AnalysisError as exc:
                status_code, result_code = exc.status_code, exc.code
                return analysis_error(status_code, result_code, trace_id)
            finally:
                logger.info(
                    "trace_id=%s module=analysis status_code=%s code=%s elapsed_ms=%.2f",
                    trace_id, status_code, result_code, (time.perf_counter() - started) * 1000,
                )

        return handle


_jobs: set[asyncio.Task] = set()
_slots: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = weakref.WeakKeyDictionary()


async def _in_turn(job: Coroutine):
    """차례가 온 뒤에 시작한다. 기다리는 동안 queued 로 남아 선점 기한이 줄지 않는다."""
    loop = asyncio.get_running_loop()
    slots = _slots.get(loop)
    if slots is None:
        slots = _slots[loop] = asyncio.Semaphore(settings.JOB_SLOTS)
    async with slots:
        return await job


def run_detached(job: Coroutine) -> None:
    """판독 · 정리를 요청과 떼어 돌린다. 같은 연결의 다음 요청이 기다리지 않는다."""
    task = asyncio.get_running_loop().create_task(job)
    _jobs.add(task)
    task.add_done_callback(_finished)


def _finished(task: asyncio.Task) -> None:
    _jobs.discard(task)
    if not task.cancelled() and task.exception() is not None:
        logger.error("module=analysis code=DETACHED_JOB_FAILED error=%s", type(task.exception()).__name__)


async def wait_detached() -> None:
    """떼어 낸 작업이 모두 끝날 때까지 (테스트 · 측정용)."""
    while _jobs:
        await asyncio.gather(*list(_jobs), return_exceptions=True)


router = APIRouter(prefix="/v1", tags=["analysis"], route_class=AnalysisRoute)


def get_analysis_repository() -> AnalysisRepository:
    from app.db import SessionLocal

    from .repository import SqlAlchemyAnalysisRepository

    return SqlAlchemyAnalysisRepository(SessionLocal)


def get_object_storage() -> ObjectStorage:
    return default_storage()


def get_analysis_service(
    repo: AnalysisRepository = Depends(get_analysis_repository),
    storage: ObjectStorage = Depends(get_object_storage),
) -> AnalysisService:
    return AnalysisService(repo, storage)


def get_analysis_worker(
    repo: AnalysisRepository = Depends(get_analysis_repository),
) -> AnalysisWorker:
    return default_worker(repo)


async def _read_limited(file: UploadFile) -> bytes:
    data = await file.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise FileTooLarge("file too large")
    return data


@router.post("/analyses", status_code=202, response_model=AnalysisAccepted)
async def create_analysis(
    request: Request,
    kind: AnalysisKind = Form(...),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    service: AnalysisService = Depends(get_analysis_service),
    worker: AnalysisWorker = Depends(get_analysis_worker),
) -> AnalysisAccepted:
    data = await _read_limited(file)
    record = await service.submit(user.id, kind, data, request.state.trace_id)
    run_detached(_in_turn(worker.run_once(record.id)))
    return AnalysisAccepted(id=record.id)


@router.get("/analyses/{id}", response_model=AnalysisOut, response_model_exclude_none=True)
async def read_analysis(
    id: UUID,
    user: User = Depends(get_current_user),
    service: AnalysisService = Depends(get_analysis_service),
) -> AnalysisOut:
    return await service.get(user.id, id)


@router.delete("/analyses/{id}", status_code=202, response_model=AnalysisDeleted)
async def delete_analysis(
    id: UUID,
    user: User = Depends(get_current_user),
    service: AnalysisService = Depends(get_analysis_service),
    worker: AnalysisWorker = Depends(get_analysis_worker),
) -> AnalysisDeleted:
    record = await service.delete(user.id, id)
    run_detached(worker.cleanup_once())
    return AnalysisDeleted(id=record.id)
