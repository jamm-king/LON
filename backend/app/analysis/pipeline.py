"""대화 한 건을 판독 결과로 (DB 없이 순수 계산)."""
from dataclasses import dataclass

from . import settings
from .ai import AnalysisModel, Embedder
from .cpu import offload
from .errors import GroupChatUnsupported, InsufficientData
from .kakao import Conversation
from .masking import PARTNER, labeled_lines, speaker_labels
from .schemas import Clue, Hint
from .stats import compute_stats, stat_interest_score


@dataclass(frozen=True)
class ChunkDraft:
    ordinal: int
    content: str
    embedding: list[float]
    model_key: str


@dataclass(frozen=True)
class Outcome:
    summary: str
    explanation: str
    score: int | None
    shares: tuple[int, int] | None
    stats: dict
    clues: list[Clue]
    hints: list[Hint]
    chunks: list[ChunkDraft]


def check_conversation(conv: Conversation) -> None:
    """판독 가능한 1:1 대화인지."""
    if len(conv.speakers) > 2:
        raise GroupChatUnsupported("group chat")
    if len(conv.speakers) < 2 or len(conv.utterances) < settings.MIN_MESSAGES:
        raise InsufficientData("not enough messages")


def make_windows(lines: list[str]) -> list[str]:
    """겹치는 검색 구간."""
    size, stride = settings.CHUNK_SIZE, settings.CHUNK_STRIDE
    starts = range(0, max(len(lines) - size, 0) + 1, stride)
    windows = ["\n".join(lines[s:s + size]) for s in starts]
    covered = (list(starts)[-1] + size) if windows else 0
    if covered < len(lines):
        windows.append("\n".join(lines[-size:]))
    return windows


def _prepare(conv: Conversation, kind: str) -> tuple[list[str], dict]:
    """이름표 붙인 줄과 통계."""
    check_conversation(conv)
    labels = speaker_labels(conv, "relation" if kind == "interest" else "order")
    return labeled_lines(conv, labels), compute_stats(conv, labels)


async def analyze(conv: Conversation, kind: str, model: AnalysisModel, embedder: Embedder) -> Outcome:
    """판독 한 건."""
    lines, stats = await offload(_prepare, conv, kind)

    if kind == "interest":
        ai = await model.interpret_interest(lines, stats)
        stat_score = stat_interest_score(stats, PARTNER)
        stats = {**stats, "stat_score": stat_score, "ai_score": ai.score}
        score, shares = round((stat_score + ai.score) / 2), None
    else:
        ai = await model.judge_dispute(lines, stats)
        score, shares = None, (ai.shares[0], ai.shares[1])

    windows = await offload(make_windows, lines)
    vectors = await embedder.embed(windows)
    chunks = [
        ChunkDraft(i, text, vec, embedder.model_key)
        for i, (text, vec) in enumerate(zip(windows, vectors))
    ]
    return Outcome(
        summary=ai.summary,
        explanation=ai.explanation,
        score=score,
        shares=shares,
        stats=stats,
        clues=list(ai.clues),
        hints=list(ai.hints),
        chunks=chunks,
    )
