"""무거운 계산을 따로 돌려 접수 · 조회가 기다리지 않게 한다 (NF-03)."""
import asyncio
import weakref
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from typing import TypeVar

from . import settings

T = TypeVar("T")
_slots: "weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]" = (
    weakref.WeakKeyDictionary()
)
_pool: ProcessPoolExecutor | None = None
_starting = asyncio.Lock()


def _noop() -> None:
    return None


def _start_pool() -> ProcessPoolExecutor:
    """풀을 만들고 프로세스를 미리 띄운다 (스레드에서)."""
    global _pool
    if _pool is None:
        pool = ProcessPoolExecutor(max_workers=settings.CPU_SLOTS)
        pool.submit(_noop).result()
        _pool = pool
    return _pool


async def _executor() -> ProcessPoolExecutor | None:
    """CPU_MODE=process 면 프로세스 풀, 아니면 None(스레드)."""
    if settings.CPU_MODE != "process":
        return None
    if _pool is not None:
        return _pool
    async with _starting:
        return await asyncio.to_thread(_start_pool)


async def offload(fn: Callable[..., T], *args) -> T:
    """fn(*args) 를 풀에서. 루프마다 CPU_SLOTS 개까지."""
    loop = asyncio.get_running_loop()
    slots = _slots.get(loop)
    if slots is None:
        slots = _slots[loop] = asyncio.Semaphore(settings.CPU_SLOTS)
    async with slots:
        return await loop.run_in_executor(await _executor(), fn, *args)
