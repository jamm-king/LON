"""판독 AI. 기본은 규칙 모델, ANALYSIS_AI_PROVIDER=gemini 면 Gemini."""
import asyncio
import math
import re
import zlib
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from . import settings
from .cpu import offload
from .errors import AiUnavailable
from .masking import FIRST, ME, PARTNER, SECOND
from .schemas import AiDispute, AiInterest, Clue, Hint

_DAY = re.compile(r"(월|화|수|목|금|토|일)요일|주말|내일|모레|오늘")
_PLAN = re.compile(r"약속|만나|보자|볼래|갈래|어때|가자")
_TIME = re.compile(r"\d{1,2}시|점심|저녁|아침|시간")
PLACES = ("성수", "홍대", "강남", "연남", "이태원", "잠실", "한남", "을지로", "망원", "합정")
PLACE_KEYWORDS = {"성수": "성수동 디저트"}
_POSITIVE = ("좋아", "보고 싶", "보고싶", "볼래", "같이", "고마워", "재밌", "기대", "ㅎㅎ", "ㅋㅋ")
_NEGATIVE = ("바빠", "나중에", "글쎄", "됐어", "싫어", "피곤", "다음에", "몰라")
_HARSH = ("왜", "맨날", "항상", "진짜", "짜증", "됐어", "몰라", "어이없", "답답")
_ADMIT = ("미안", "잘못", "못 했", "못 한", "깜빡", "늦어서")


def split_line(line: str) -> tuple[str, str]:
    """'이름표: 내용' 나누기."""
    label, _, text = line.partition(": ")
    return label, text


def _count(text: str, words: tuple[str, ...]) -> int:
    return sum(text.count(w) for w in words)


def _speaker_row(stats: dict, label: str) -> dict | None:
    return next((r for r in stats.get("speakers", []) if r["label"] == label), None)


class AnalysisModel(Protocol):
    async def interpret_interest(self, lines: list[str], stats: dict) -> AiInterest: ...

    async def judge_dispute(self, lines: list[str], stats: dict) -> AiDispute: ...


def rule_summary(lines: list[str], relation: str) -> str:
    """약속 · 시간 발화 위주 요약."""
    key = [ln for ln in lines if _PLAN.search(ln) or _DAY.search(ln) or _TIME.search(ln)]
    picked = (key or lines)[:3]
    quoted = ", ".join(f'{split_line(ln)[0]} "{split_line(ln)[1][:60]}"' for ln in picked)
    return f"{relation} 1:1 대화(메시지 {len(lines)}개). 주요 발화: {quoted}."


def _place_hints(text: str) -> list[Hint]:
    for place in PLACES:
        if place in text:
            return [Hint(kind="place", keyword=PLACE_KEYWORDS.get(place, f"{place} 데이트"))]
    return []


class RuleBasedModel:
    """키 없이 도는 고정 모델."""

    async def interpret_interest(self, lines: list[str], stats: dict) -> AiInterest:
        partner_texts = [split_line(ln)[1] for ln in lines if split_line(ln)[0] == PARTNER]
        joined = "\n".join(partner_texts)
        score = max(0, min(100, 50 + 10 * (_count(joined, _POSITIVE) - _count(joined, _NEGATIVE))))
        partner = _speaker_row(stats, PARTNER) or {}
        me = _speaker_row(stats, ME) or {}

        clues: list[Clue] = []
        plan = next((t for t in partner_texts if _PLAN.search(t) and (_DAY.search(t) or _TIME.search(t))), None)
        if plan:
            when = _DAY.search(plan) or _TIME.search(plan)
            place = next((p for p in PLACES if p in plan), None)
            where = f" {place}에서" if place else ""
            clues.append(Clue(title="구체적인 약속을 잡았어요", detail=f"상대가 {when.group(0)}{where} 보자고 했어요."))
        p_init, m_init = partner.get("initiations", 0), me.get("initiations", 0)
        if p_init and p_init >= m_init:
            clues.append(Clue(title="상대가 먼저 말을 걸었어요", detail=f"대화 시작 {p_init + m_init}번 중 {p_init}번을 상대가 열었어요."))
        p_msgs, p_q = partner.get("message_count", 0), partner.get("question_count", 0)
        if p_q:
            clues.append(Clue(title="상대가 질문을 이어 갔어요", detail=f"상대 메시지 {p_msgs}개 중 {p_q}개가 질문이었어요."))
        avg = partner.get("avg_reply_seconds")
        if avg is not None and avg <= 600:
            clues.append(Clue(title="답장이 빨랐어요", detail=f"상대의 평균 답장 시간은 약 {max(1, round(avg / 60))}분이에요."))

        if plan:
            explanation = "상대가 먼저 약속을 제안했어요" if p_init else "상대가 약속에 적극적이었어요"
        elif clues:
            explanation = clues[0].title
        else:
            explanation = "뚜렷한 단서가 많지 않았어요"
        return AiInterest(
            summary=rule_summary(lines, "상대와 나의"),
            explanation=explanation,
            score=score,
            clues=clues[:3],
            hints=_place_hints(joined),
        )

    async def judge_dispute(self, lines: list[str], stats: dict) -> AiDispute:
        texts = {FIRST: [], SECOND: []}
        for ln in lines:
            label, text = split_line(ln)
            texts.setdefault(label, []).append(text)
        harsh = {k: _count("\n".join(v), _HARSH) for k, v in texts.items()}
        admit = {k: _count("\n".join(v), _ADMIT) for k, v in texts.items()}
        fault = {k: 1 + harsh[k] + admit[k] for k in (FIRST, SECOND)}
        first = round(100 * fault[FIRST] / (fault[FIRST] + fault[SECOND]))

        both_time = all(any(_TIME.search(t) for t in texts[k]) for k in (FIRST, SECOND))
        explanation = "약속 시간을 서로 다르게 이해했어요" if both_time else "서로 기대한 것이 엇갈렸어요"
        clues = []
        for index, label in enumerate((FIRST, SECOND)):
            parts = []
            if harsh[label]:
                parts.append(f"날카로운 표현이 {harsh[label]}번 나왔어요.")
            if admit[label]:
                parts.append(f"잘못을 인정한 말이 {admit[label]}번 있었어요.")
            clues.append(Clue(title=label, detail=" ".join(parts) or "뚜렷한 단서가 적었어요.", speaker=index))
        return AiDispute(
            summary=rule_summary(lines, "두 화자의"),
            explanation=explanation,
            shares=[first, 100 - first],
            clues=clues,
            hints=[Hint(kind="gift", keyword="화해 꽃다발")],
        )


class _RawClue(BaseModel):
    title: str
    detail: str
    speaker: int | None = None


class _RawHint(BaseModel):
    kind: str
    keyword: str


class GeminiReport(BaseModel):
    """Gemini 가 돌려줄 JSON."""

    summary: str
    explanation: str
    score: int | None = None
    shares: list[int] | None = None
    clues: list[_RawClue] = []
    hints: list[_RawHint] = []


_INSTRUCTION = """너는 연애 대화를 읽는 판독 도우미야. 아래 카카오톡 대화는 이름과 번호를 가린 것이다.
규칙: 대화에 있는 내용만 근거로 삼고, 단정하지 말고, 한국어 해요체로 짧게 쓴다.
summary: 상담사가 참고할 사실 요약 (누가 무엇을 제안 · 약속 · 다퉜는지, 날짜와 장소 포함, 300자 이내)
explanation: 결과 화면 제목 한 줄 (30자 이내, 해요체)
clues: 근거 최대 3개. title 20자 이내, detail 60자 이내
hints: 추천 키워드 최대 2개. kind 는 place(장소) 또는 gift(선물), keyword 는 검색어 (예: 성수동 디저트, 화해 꽃다발)
"""
_INTEREST = "score: '상대'가 '나'에게 보이는 호감도 0~100 정수. shares 는 비운다."
_DISPUTE = (
    "shares: [첫 번째 화자 과실 %, 두 번째 화자 과실 %] 정수 두 개, 합 100. score 는 비운다. "
    "clues 의 speaker 는 첫 번째 화자 0, 두 번째 화자 1."
)

T = TypeVar("T", bound=BaseModel)


def _gemini_client():
    from google import genai

    if not settings.GEMINI_API_KEY:
        raise AiUnavailable("gemini key missing")
    return genai.Client(api_key=settings.GEMINI_API_KEY)


async def gemini_json(client, contents, schema: type[T], model: str | None = None) -> T:
    """Gemini JSON 호출 + 검증."""
    from google.genai import types

    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=schema,
        temperature=0.2,
    )
    try:
        response = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=model or settings.GEMINI_MODEL, contents=contents, config=config,
            ),
            timeout=settings.AI_TIMEOUT_SECONDS,
        )
        return schema.model_validate_json(response.text or "")
    except (ValidationError, asyncio.TimeoutError) as exc:
        raise AiUnavailable(type(exc).__name__) from exc
    except AiUnavailable:
        raise
    except Exception as exc:  # 공급자 오류는 모두 재시도 대상
        raise AiUnavailable(type(exc).__name__) from exc


def _cut(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def normalize_shares(raw: list[int] | None) -> list[int]:
    """두 값 → 합 100."""
    if not raw or len(raw) < 2:
        return [50, 50]
    a, b = max(0, raw[0]), max(0, raw[1])
    if a + b == 0:
        return [50, 50]
    first = round(100 * a / (a + b))
    return [first, 100 - first]


def tidy(raw: GeminiReport, kind: str) -> AiInterest | AiDispute:
    """AI 출력 길이 · 범위 정리."""
    clues = [
        Clue(
            title=_cut(c.title, 60) or "단서",
            detail=_cut(c.detail, 200) or "-",
            speaker=c.speaker if kind == "dispute" and c.speaker in (0, 1) else None,
        )
        for c in raw.clues[:3]
        if c.title.strip() and c.detail.strip()
    ]
    hints = [
        Hint(kind=h.kind, keyword=_cut(h.keyword, 50))
        for h in raw.hints
        if h.kind in ("place", "gift") and h.keyword.strip()
    ][:2]
    base = dict(
        summary=_cut(raw.summary, 800) or "요약 없음",
        explanation=_cut(raw.explanation, 120) or "결과를 정리했어요",
        clues=clues,
        hints=hints,
    )
    if kind == "interest":
        return AiInterest(**base, score=max(0, min(100, raw.score if raw.score is not None else 50)))
    return AiDispute(**base, shares=normalize_shares(raw.shares))


class GeminiModel:
    """Gemini 판독 (무료 등급)."""

    def __init__(self, client=None) -> None:
        self._client = client

    @property
    def client(self):
        if self._client is None:
            self._client = _gemini_client()
        return self._client

    async def _ask(self, lines: list[str], stats: dict, extra: str, kind: str):
        prompt = f"{_INSTRUCTION}\n{extra}\n\n통계: {stats}\n\n대화:\n" + "\n".join(lines)
        raw = await gemini_json(self.client, prompt, GeminiReport)
        return tidy(raw, kind)

    async def interpret_interest(self, lines: list[str], stats: dict) -> AiInterest:
        return await self._ask(lines, stats, _INTEREST, "interest")

    async def judge_dispute(self, lines: list[str], stats: dict) -> AiDispute:
        return await self._ask(lines, stats, _DISPUTE, "dispute")


class Embedder(Protocol):
    model_key: str

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashingEmbedder:
    """글자 두 개씩 해시한 고정 벡터."""

    model_key = "hash-bigram-256-v1"
    dim = 256

    def _one(self, text: str) -> list[float]:
        compact = re.sub(r"\s+", "", text)
        vec = [0.0] * self.dim
        grams = [compact[i:i + 2] for i in range(max(len(compact) - 1, 1))]
        for gram in grams:
            vec[zlib.crc32(gram.encode()) % self.dim] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def _many(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return await offload(self._many, texts)


class GeminiEmbedder:
    """Gemini 임베딩."""

    def __init__(self, client=None, dim: int = 768) -> None:
        self._client = client
        self.dim = dim
        self.model_key = f"{settings.GEMINI_EMBED_MODEL}-{dim}"

    async def embed(self, texts: list[str]) -> list[list[float]]:
        from google.genai import types

        client = self._client or _gemini_client()
        try:
            result = await asyncio.wait_for(
                client.aio.models.embed_content(
                    model=settings.GEMINI_EMBED_MODEL,
                    contents=texts,
                    config=types.EmbedContentConfig(output_dimensionality=self.dim),
                ),
                timeout=settings.AI_TIMEOUT_SECONDS,
            )
            return [list(e.values) for e in result.embeddings]
        except Exception as exc:
            raise AiUnavailable(type(exc).__name__) from exc


def cosine_distance(a: list[float], b: list[float]) -> float:
    """1 - 코사인 유사도."""
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return 1 - dot / (na * nb)


def default_model() -> AnalysisModel:
    """설정에 맞는 판독 모델."""
    return GeminiModel() if settings.AI_PROVIDER == "gemini" else RuleBasedModel()


def default_embedder() -> Embedder:
    """설정에 맞는 임베딩."""
    return GeminiEmbedder() if settings.EMBEDDER == "gemini" else HashingEmbedder()
