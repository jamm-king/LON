from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID, uuid4

from app.analysis import public as analysis
from app.analysis.errors import AnalysisError

from . import store
from .graph import Exchange, graph
from .models import CounselSession
from .store import Checkpoint, CounselError
from .schemas import PersonaId, TurnDelta, TurnDone, TurnHint

DEMO_SESSION_ID = "3dceaf4a-aa05-4e6b-bbdc-b76a65824317"

# Reserved for the shared W1B sample, which has no database row.
DEMO_ANALYSIS_ID = UUID("71074d69-e394-4d93-8342-de108d2b5455")
DEMO_SUMMARY = (
    '상대와 나의 1:1 대화(메시지 4개). 주요 발화: 상대 "이번 주 토요일에 성수에서 볼래?", '
    '상대 "오후 2시에 성수역 3번 출구 어때?".'
)


async def read_summary(actor_id: int, analysis_id: UUID) -> str:
    try:
        result = await analysis.get_summary(actor_id, analysis_id)
    except AnalysisError as exc:
        raise CounselError(exc.status_code, exc.code) from exc
    return result.summary


async def create_session(
    actor_id: int, persona_id: PersonaId, analysis_id: UUID | None = None
) -> CounselSession:
    demo = analysis_id == DEMO_ANALYSIS_ID
    if analysis_id is not None and not demo:
        await read_summary(actor_id, analysis_id)
    session = CounselSession(
        id=uuid4(), owner_id=actor_id, persona_id=persona_id,
        analysis_id=None if demo else analysis_id,
    )
    await Checkpoint(actor_id, session.id).initialize(demo)
    await store.save_session(session)
    return session


@dataclass(frozen=True)
class Turn:
    deltas: tuple[str, ...]
    interrupted: bool = False
    hints: tuple[TurnHint, ...] = ()


DEMO_TURNS = {
    "친구와 주말 약속을 잡고 싶어요.": Turn(
        ("어떤 시간대에 ", "만나고 싶으세요?"),
    ),
    "토요일 오후가 좋아요.": Turn(
        ("토요일 오후에 만나자고 제안하고, ", "친구에게 편한 시간도 물어보세요."),
    ),
    "친구와 약속 장소를 정하고 싶어요.": Turn(
        ("서로 가기 편한 곳을 ", "먼저 확인해 보세요. 다음으로 "),
        interrupted=True,
    ),
}


def replay(saved: Exchange, text: str) -> Turn:
    if saved["text"] != text:
        raise CounselError(409, "TURN_ID_CONFLICT")
    return Turn(
        tuple(saved["deltas"]),
        hints=tuple(TurnHint.model_validate(hint) for hint in saved.get("hints", [])),
    )


async def resolve_turn(actor_id: int, session_id: str, text: str, turn_id: str) -> Turn:
    if session_id == DEMO_SESSION_ID:
        if text not in DEMO_TURNS:
            raise CounselError(422, "INVALID_INPUT")
        return DEMO_TURNS[text]

    try:
        sid = UUID(session_id)
    except ValueError:
        raise CounselError(404, "SESSION_NOT_FOUND") from None
    session = await store.load_session(actor_id, sid)
    if session is None:
        raise CounselError(404, "SESSION_NOT_FOUND")

    # Recheck ownership and readiness before replaying cached content too.
    summary = None
    if session.analysis_id:
        summary = await read_summary(actor_id, session.analysis_id)
    checkpoint = Checkpoint(actor_id, sid)
    # Completed turns remain replayable while a later question is running.
    saved = await checkpoint.replay(turn_id)
    if saved:
        return replay(saved, text)

    async with checkpoint:
        history, demo, saved = await checkpoint.read(turn_id)
        if saved:
            return replay(saved, text)

        hints: list[TurnHint] = []
        if text == "판독 요약을 다시 보여 주세요.":
            linked_summary = DEMO_SUMMARY if demo else summary
            if not linked_summary:
                raise CounselError(422, "INVALID_INPUT")
            deltas = ["함께 살펴볼까요? ", linked_summary]
        elif text in DEMO_TURNS and DEMO_TURNS[text].interrupted:
            # Simulate a dropped connection only on the first delivery. The
            # authoritative response is complete before sending any SSE bytes.
            partial = DEMO_TURNS[text]
            deltas = [*partial.deltas, "두 분의 중간 지점을 골라 보세요."]
            await checkpoint.commit(turn_id, history, {"text": text, "deltas": deltas})
            return partial
        elif not summary and text in DEMO_TURNS and (
            not history or history[-1]["text"] == "친구와 주말 약속을 잡고 싶어요."
        ):
            deltas = list(DEMO_TURNS[text].deltas)
        else:
            result = await graph.ainvoke({
                "persona": session.persona_id, "text": text, "history": history, "summary": summary,
            })
            deltas = result["deltas"]
            hints = result["hints"]

        await checkpoint.commit(turn_id, history, {
            "text": text, "deltas": deltas, "hints": [hint.model_dump() for hint in hints],
        })
        return Turn(tuple(deltas), hints=tuple(hints))


async def stream_turn(turn_id: str, turn: Turn) -> AsyncIterator[str]:
    for text in turn.deltas:
        delta = TurnDelta(turn_id=turn_id, text=text)
        yield f"event: delta\ndata: {delta.model_dump_json()}\n\n"

    if not turn.interrupted:
        done = TurnDone(turn_id=turn_id, hints=list(turn.hints))
        yield f"event: done\ndata: {done.model_dump_json()}\n\n"
