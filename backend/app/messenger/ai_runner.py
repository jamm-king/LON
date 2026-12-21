"""채팅방 AI 요청 실행 어댑터 (A advise / B judge)."""
import asyncio
from collections.abc import Awaitable, Callable, Sequence
from typing import Literal

from app.analysis.errors import AiUnavailable
from app.analysis.public import judge
from app.counsel.public import advise
from app.counsel.store import CounselError

from .exceptions import AiUnavailableError, InvalidInputError
from .models import Message

AI_TIMEOUT_SECONDS = 15.0

AiMode = Literal["counsel", "dispute"]
ChatAiRunner = Callable[[int, AiMode, Sequence[Message]], Awaitable[str]]


async def default_run_chat_ai(
    actor_id: int,
    mode: AiMode,
    messages: Sequence[Message],
) -> str:
    try:
        async with asyncio.timeout(AI_TIMEOUT_SECONDS):
            if mode == "counsel":
                return await advise(actor_id=actor_id, messages=messages)
            return await judge(actor_id=actor_id, messages=messages)
    except CounselError as exc:
        if exc.status == 422:
            raise InvalidInputError(exc.code) from exc
        raise AiUnavailableError("AI_UNAVAILABLE") from exc
    except (AiUnavailable, TimeoutError) as exc:
        raise AiUnavailableError("AI_UNAVAILABLE") from exc
    except Exception as exc:
        raise AiUnavailableError("AI_UNAVAILABLE") from exc
