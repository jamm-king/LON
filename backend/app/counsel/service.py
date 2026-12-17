from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID, uuid4

from .schemas import PersonaId, TurnDelta, TurnDone

DEMO_SESSION_ID = "3dceaf4a-aa05-4e6b-bbdc-b76a65824317"

# W2A shares only the W1B synthetic fixture. W4A will use B's get_summary.
DEMO_ANALYSIS_ID = UUID("71074d69-e394-4d93-8342-de108d2b5455")
DEMO_SUMMARY = (
    '상대와 나의 1:1 대화(메시지 4개). 주요 발화: 상대 "이번 주 토요일에 성수에서 볼래?", '
    '상대 "오후 2시에 성수역 3번 출구 어때?".'
)


class AnalysisUnavailable(Exception):
    pass


class SessionNotFound(Exception):
    pass


@dataclass(frozen=True)
class CounselSession:
    id: UUID
    actor_id: int
    persona_id: PersonaId
    analysis_id: UUID | None
    summary: str | None


# W2A keeps session metadata in this process until the W3A storage work.
_sessions: dict[str, CounselSession] = {}


def create_session(
    actor_id: int, persona_id: PersonaId, analysis_id: UUID | None = None
) -> CounselSession:
    if analysis_id is not None and analysis_id != DEMO_ANALYSIS_ID:
        raise AnalysisUnavailable

    session = CounselSession(
        id=uuid4(),
        actor_id=actor_id,
        persona_id=persona_id,
        analysis_id=analysis_id,
        summary=DEMO_SUMMARY if analysis_id is not None else None,
    )
    _sessions[str(session.id)] = session
    return session


@dataclass(frozen=True)
class DemoTurn:
    deltas: tuple[str, ...]
    interrupted: bool = False


DEMO_TURNS = {
    "친구와 주말 약속을 잡고 싶어요.": DemoTurn(
        ("어떤 시간대에 ", "만나고 싶으세요?"),
    ),
    "토요일 오후가 좋아요.": DemoTurn(
        ("토요일 오후에 만나자고 제안하고, ", "친구에게 편한 시간도 물어보세요."),
    ),
    "친구와 약속 장소를 정하고 싶어요.": DemoTurn(
        ("서로 가기 편한 곳을 ", "먼저 확인해 보세요. 다음으로 "),
        interrupted=True,
    ),
}


def resolve_turn(actor_id: int, session_id: str, text: str) -> DemoTurn | None:
    if session_id != DEMO_SESSION_ID:
        session = _sessions.get(session_id)
        if session is None or session.actor_id != actor_id:
            raise SessionNotFound
        if text == "판독 요약을 다시 보여 주세요." and session.summary is not None:
            return DemoTurn(("함께 살펴볼까요? ", session.summary))

    return DEMO_TURNS.get(text)


async def stream_turn(turn_id: str, turn: DemoTurn) -> AsyncIterator[str]:
    for text in turn.deltas:
        delta = TurnDelta(turn_id=turn_id, text=text)
        yield f"event: delta\ndata: {delta.model_dump_json()}\n\n"

    if not turn.interrupted:
        done = TurnDone(turn_id=turn_id, hints=[])
        yield f"event: done\ndata: {done.model_dump_json()}\n\n"
