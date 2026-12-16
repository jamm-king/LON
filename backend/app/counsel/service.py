from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID, uuid4

from .schemas import PersonaId, TurnDelta, TurnDone

DEMO_SESSION_ID = "3dceaf4a-aa05-4e6b-bbdc-b76a65824317"


@dataclass(frozen=True)
class CounselSession:
    id: UUID
    actor_id: int
    persona_id: PersonaId


# W2A keeps session metadata in this process until the W3A storage work.
_sessions: dict[str, CounselSession] = {}


def create_session(actor_id: int, persona_id: PersonaId) -> CounselSession:
    session = CounselSession(id=uuid4(), actor_id=actor_id, persona_id=persona_id)
    _sessions[str(session.id)] = session
    return session


def can_open_session(actor_id: int, session_id: str) -> bool:
    if session_id == DEMO_SESSION_ID:
        return True

    session = _sessions.get(session_id)
    return session is not None and session.actor_id == actor_id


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


async def stream_turn(turn_id: str, turn: DemoTurn) -> AsyncIterator[str]:
    for text in turn.deltas:
        delta = TurnDelta(turn_id=turn_id, text=text)
        yield f"event: delta\ndata: {delta.model_dump_json()}\n\n"

    if not turn.interrupted:
        done = TurnDone(turn_id=turn_id, hints=[])
        yield f"event: done\ndata: {done.model_dump_json()}\n\n"
