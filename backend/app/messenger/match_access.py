"""D 모듈(매칭) 연동 전까지 사용하는 매칭 참여자·대화 권한 확인 어댑터."""
from collections.abc import Awaitable, Callable
from uuid import UUID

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
    """D의 app.discovery.service.get_chat_pair 구현 전까지 고정 매칭으로 검증한다."""
    # TODO(W2D): D가 get_chat_pair(actor_id, match_id)를 제공하면 실제 함수 호출로 전환
    entry = _DEMO_MATCHES.get(match_id)
    if entry is None:
        raise MatchNotFoundError("match not found")
    user_a, user_b, can_chat = entry
    if actor_id not in (user_a, user_b):
        raise MatchNotFoundError("match not found")
    if not can_chat:
        raise ChatNotAllowedError("chat not allowed")
    return user_a, user_b
