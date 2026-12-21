"""매칭 참여자·대화 권한 확인 어댑터. 앱은 D 의 get_chat_pair, 시험은 고정 매칭을 쓴다."""
from collections.abc import Awaitable, Callable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.discovery import service as discovery

from .exceptions import ChatNotAllowedError, MatchNotFoundError

ChatPairChecker = Callable[[int, UUID], Awaitable[tuple[int, int]]]

# docs/verification.md 기준 참여자 7·8, 비참여자 9용 고정 테스트 매칭
DEMO_ALLOWED_MATCH_ID = UUID("11111111-1111-4111-8111-111111111111")
DEMO_FORBIDDEN_MATCH_ID = UUID("22222222-2222-4222-8222-222222222222")
DEMO_SECOND_ALLOWED_MATCH_ID = UUID("33333333-3333-4333-8333-333333333333")

_DEMO_MATCHES: dict[UUID, tuple[int, int, bool]] = {
    DEMO_ALLOWED_MATCH_ID: (7, 8, True),
    DEMO_FORBIDDEN_MATCH_ID: (7, 8, False),
    DEMO_SECOND_ALLOWED_MATCH_ID: (7, 8, True),
}


async def default_get_chat_pair(actor_id: int, match_id: UUID) -> tuple[int, int]:
    """DB 없이 고정 매칭으로 검증하는 시험용 checker. 앱은 discovery_checker 를 쓴다."""
    entry = _DEMO_MATCHES.get(match_id)
    if entry is None:
        raise MatchNotFoundError("match not found")
    user_a, user_b, can_chat = entry
    if actor_id not in (user_a, user_b):
        raise MatchNotFoundError("match not found")
    if not can_chat:
        raise ChatNotAllowedError("chat not allowed")
    return user_a, user_b


def discovery_checker(db: AsyncSession) -> ChatPairChecker:
    """D의 matches 테이블로 확인하는 checker. 메신저가 쓰는 세션을 그대로 넘겨 커넥션을 하나만 쓴다.

    D의 예외를 메신저 예외(404·403)로 바꾼다.
    """

    async def check(actor_id: int, match_id: UUID) -> tuple[int, int]:
        try:
            return await discovery.get_chat_pair(actor_id, match_id, db)
        except discovery.MatchNotFound as exc:
            raise MatchNotFoundError("match not found") from exc
        except discovery.ChatNotAllowed as exc:
            raise ChatNotAllowedError("chat not allowed") from exc

    return check
