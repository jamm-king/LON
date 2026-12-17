"""B-05~06 규칙 모델 · Gemini 감싸기 · 임베딩 · 캡처."""
import asyncio
import json

import pytest

from app.analysis import ai, capture, settings
from app.analysis.ai import (
    GeminiEmbedder,
    GeminiModel,
    GeminiReport,
    HashingEmbedder,
    RuleBasedModel,
    cosine_distance,
    normalize_shares,
    tidy,
)
from app.analysis.capture import (
    GeminiCaptureReader,
    SampleCaptureReader,
    reading_to_conversation,
    sniff_image,
)
from app.analysis.errors import AiUnavailable, UnreadableCapture
from app.analysis.masking import FIRST, ME, PARTNER, SECOND
from app.analysis.samples import PROMISE_CAPTURE, PROMISE_UTTERANCES, read_sample
from app.analysis.schemas import AiDispute, AiInterest, CaptureMessage, CaptureReading

PROMISE_LINES = [
    "상대: 이번 주 토요일에 성수에서 볼래?",
    "나: 좋아! 몇 시쯤?",
    "상대: 오후 2시에 성수역 3번 출구 어때?",
    "나: 응 그때 봐 ㅎㅎ",
]
PROMISE_STATS = {"speakers": [
    {"label": PARTNER, "message_count": 2, "question_count": 2, "laugh_count": 0, "initiations": 1, "avg_reply_seconds": 60},
    {"label": ME, "message_count": 2, "question_count": 1, "laugh_count": 1, "initiations": 0, "avg_reply_seconds": 240},
]}


async def test_rule_interest_on_promise_sample():
    result = await RuleBasedModel().interpret_interest(PROMISE_LINES, PROMISE_STATS)
    assert result.score == 60
    assert result.explanation == "상대가 먼저 약속을 제안했어요"
    assert [c.title for c in result.clues] == [
        "구체적인 약속을 잡았어요", "상대가 먼저 말을 걸었어요", "상대가 질문을 이어 갔어요",
    ]
    assert result.clues[0].detail == "상대가 토요일 성수에서 보자고 했어요."
    assert [h.model_dump() for h in result.hints] == [{"kind": "place", "keyword": "성수동 디저트"}]
    assert "토요일" in result.summary


async def test_rule_interest_reads_only_partner_words():
    lines = ["나: 좋아 좋아 좋아 같이 가자", "상대: 바빠 나중에", "상대: 글쎄"]
    result = await RuleBasedModel().interpret_interest(lines, {"speakers": []})
    assert result.score == 20
    assert result.explanation == "뚜렷한 단서가 많지 않았어요"
    assert result.hints == []


async def test_rule_interest_score_is_clamped():
    lines = ["상대: " + "좋아 " * 20]
    assert (await RuleBasedModel().interpret_interest(lines, {"speakers": []})).score == 100
    lines = ["상대: " + "싫어 " * 20]
    assert (await RuleBasedModel().interpret_interest(lines, {"speakers": []})).score == 0


async def test_rule_interest_fast_reply_clue_and_other_place():
    stats = {"speakers": [{"label": PARTNER, "message_count": 1, "question_count": 0, "laugh_count": 0, "initiations": 0, "avg_reply_seconds": 120}]}
    result = await RuleBasedModel().interpret_interest(["상대: 홍대 맛집 알아"], stats)
    assert result.clues[0].title == "답장이 빨랐어요"
    assert result.clues[0].detail == "상대의 평균 답장 시간은 약 2분이에요."
    assert result.hints[0].keyword == "홍대 데이트"


async def test_rule_dispute_shares_and_clues():
    lines = [
        f"{FIRST}: 어디야? 12시에 보기로 했잖아",
        f"{SECOND}: 점심쯤이라고 해서 2시인 줄 알았어",
        f"{FIRST}: 점심이 왜 2시야 진짜 맨날 늦어",
        f"{SECOND}: 미리 말 못 한 건 미안해",
    ]
    result = await RuleBasedModel().judge_dispute(lines, {})
    assert result.shares == [57, 43]
    assert sum(result.shares) == 100
    assert result.explanation == "약속 시간을 서로 다르게 이해했어요"
    assert [(c.title, c.speaker) for c in result.clues] == [(FIRST, 0), (SECOND, 1)]
    assert result.hints[0].model_dump() == {"kind": "gift", "keyword": "화해 꽃다발"}


async def test_rule_dispute_without_cues_is_even():
    result = await RuleBasedModel().judge_dispute([f"{FIRST}: 그래", f"{SECOND}: 응"], {})
    assert result.shares == [50, 50]
    assert result.explanation == "서로 기대한 것이 엇갈렸어요"
    assert result.clues[0].detail == "뚜렷한 단서가 적었어요."


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(None, [50, 50]), ([30], [50, 50]), ([0, 0], [50, 50]), ([30, 70], [30, 70]), ([1, 2], [33, 67]), ([-5, 10], [0, 100])],
)
def test_normalize_shares(raw, expected):
    assert normalize_shares(raw) == expected
    assert sum(normalize_shares(raw)) == 100


def test_tidy_cuts_and_filters():
    raw = GeminiReport(
        summary="요약 " * 500,
        explanation="제목",
        score=140,
        clues=[{"title": "가" * 100, "detail": "나", "speaker": 1}, {"title": " ", "detail": "x"}] * 3,
        hints=[{"kind": "car", "keyword": "x"}, {"kind": "gift", "keyword": "꽃"}, {"kind": "place", "keyword": "카페"}, {"kind": "place", "keyword": "공원"}],
    )
    result = tidy(raw, "interest")
    assert isinstance(result, AiInterest)
    assert result.score == 100
    assert len(result.summary) <= 800
    assert len(result.clues) == 2 and len(result.clues[0].title) == 60
    assert result.clues[0].speaker is None
    assert [h.keyword for h in result.hints] == ["꽃", "카페"]


def test_tidy_dispute_keeps_speaker_and_fixes_sum():
    raw = GeminiReport(summary="s", explanation="e", shares=[3, 1], clues=[{"title": "t", "detail": "d", "speaker": 1}])
    result = tidy(raw, "dispute")
    assert isinstance(result, AiDispute)
    assert result.shares == [75, 25]
    assert result.clues[0].speaker == 1


def test_ai_dispute_schema_rejects_bad_sum():
    with pytest.raises(ValueError):
        AiDispute(summary="s", explanation="e", shares=[60, 60])


class _Response:
    def __init__(self, text):
        self.text = text


class _FakeModels:
    def __init__(self, reply=None, delay=0.0, error=None):
        self.reply, self.delay, self.error = reply, delay, error
        self.calls = []

    async def generate_content(self, model, contents, config):
        self.calls.append((model, contents, config))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error:
            raise self.error
        return _Response(self.reply)

    async def embed_content(self, model, contents, config):
        self.calls.append((model, contents, config))
        if self.error:
            raise self.error

        class _E:
            def __init__(self, v):
                self.values = v

        class _R:
            embeddings = [_E([0.1, 0.2]) for _ in contents]

        return _R()


class _FakeClient:
    def __init__(self, models):
        self.aio = type("Aio", (), {"models": models})()


async def test_gemini_model_parses_json_and_tidies():
    reply = json.dumps({"summary": "약속 요약", "explanation": "적극적이에요", "score": 82, "clues": [], "hints": [{"kind": "place", "keyword": "성수동 디저트"}]})
    models = _FakeModels(reply)
    result = await GeminiModel(_FakeClient(models)).interpret_interest(PROMISE_LINES, PROMISE_STATS)
    assert result.score == 82 and result.hints[0].keyword == "성수동 디저트"
    prompt = models.calls[0][1]
    assert "상대: 이번 주 토요일에 성수에서 볼래?" in prompt
    assert models.calls[0][2].response_mime_type == "application/json"


async def test_gemini_dispute_uses_dispute_instruction():
    reply = json.dumps({"summary": "s", "explanation": "e", "shares": [40, 60]})
    models = _FakeModels(reply)
    result = await GeminiModel(_FakeClient(models)).judge_dispute([f"{FIRST}: a", f"{SECOND}: b"], {})
    assert result.shares == [40, 60]
    assert "shares" in models.calls[0][1]


@pytest.mark.parametrize("models", [_FakeModels("not json"), _FakeModels(error=RuntimeError("429"))])
async def test_gemini_errors_become_ai_unavailable(models):
    with pytest.raises(AiUnavailable):
        await GeminiModel(_FakeClient(models)).interpret_interest(PROMISE_LINES, PROMISE_STATS)


async def test_gemini_timeout_becomes_ai_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "AI_TIMEOUT_SECONDS", 0.01)
    with pytest.raises(AiUnavailable):
        await GeminiModel(_FakeClient(_FakeModels("{}", delay=0.5))).interpret_interest(PROMISE_LINES, PROMISE_STATS)


async def test_gemini_without_key_is_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    with pytest.raises(AiUnavailable):
        await GeminiModel().interpret_interest(PROMISE_LINES, PROMISE_STATS)


def test_default_model_switch(monkeypatch):
    monkeypatch.setattr(settings, "AI_PROVIDER", "rule")
    assert isinstance(ai.default_model(), RuleBasedModel)
    assert isinstance(capture.default_capture_reader(), SampleCaptureReader)
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    assert isinstance(ai.default_model(), GeminiModel)
    assert isinstance(capture.default_capture_reader(), GeminiCaptureReader)
    monkeypatch.setattr(settings, "EMBEDDER", "gemini")
    assert isinstance(ai.default_embedder(), GeminiEmbedder)


async def test_hashing_embedder_is_stable_and_normalized():
    emb = HashingEmbedder()
    a1, a2, b = await emb.embed(["토요일 성수 약속", "토요일 성수 약속", "다툼과 사과"])
    assert a1 == a2 and len(a1) == 256
    assert sum(v * v for v in a1) == pytest.approx(1.0)
    q = (await emb.embed(["토요일 약속"]))[0]
    assert cosine_distance(q, a1) < cosine_distance(q, b)


def test_cosine_distance_edges():
    assert cosine_distance([1, 0], [1, 0]) == pytest.approx(0.0)
    assert cosine_distance([1, 0], [0, 1]) == pytest.approx(1.0)
    assert cosine_distance([0, 0], [1, 0]) == pytest.approx(1.0)


async def test_gemini_embedder_with_fake_client():
    models = _FakeModels()
    emb = GeminiEmbedder(_FakeClient(models), dim=2)
    assert await emb.embed(["a", "b"]) == [[0.1, 0.2], [0.1, 0.2]]
    assert emb.model_key.endswith("-2")
    with pytest.raises(AiUnavailable):
        await GeminiEmbedder(_FakeClient(_FakeModels(error=RuntimeError("x")))).embed(["a"])


@pytest.mark.parametrize(
    ("data", "mime"),
    [
        (b"\x89PNG\r\n\x1a\nrest", "image/png"),
        (b"\xff\xd8\xff\xe0rest", "image/jpeg"),
        (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"),
        (b"GIF89a", None),
        ("[가가] [오후 2:00] 안녕".encode(), None),
    ],
)
def test_sniff_image(data, mime):
    assert sniff_image(data) == mime


async def test_sample_capture_reader_reads_promise_capture():
    conv = await SampleCaptureReader().read(read_sample(PROMISE_CAPTURE), "image/png")
    assert conv.source_type == "image" and conv.partner == "민준"
    assert [u.text for u in conv.utterances] == [t for _, t in PROMISE_UTTERANCES]
    assert [u.speaker for u in conv.utterances] == ["민준", ME, "민준", ME]


async def test_unknown_capture_is_unreadable():
    with pytest.raises(UnreadableCapture):
        await SampleCaptureReader().read(b"\x89PNG\r\n\x1a\nother", "image/png")


@pytest.mark.parametrize(
    "reading",
    [
        CaptureReading(readable=False, messages=[CaptureMessage(side="me", text="a")]),
        CaptureReading(readable=True, messages=[]),
        CaptureReading(readable=True, messages=[CaptureMessage(side="me", text="  ")]),
    ],
)
def test_unreadable_readings(reading):
    with pytest.raises(UnreadableCapture):
        reading_to_conversation(reading)


def test_reading_without_names_uses_partner_label():
    conv = reading_to_conversation(CaptureReading(readable=True, messages=[
        CaptureMessage(side="other", text="안녕"), CaptureMessage(side="me", text="응"),
    ]))
    assert conv.partner == PARTNER
    assert [u.speaker for u in conv.utterances] == [PARTNER, ME]


async def test_gemini_capture_reader_with_fake_client():
    reply = CaptureReading(readable=True, partner_name="민준", messages=[
        CaptureMessage(side="other", speaker="민준", text="볼래?"),
        CaptureMessage(side="me", text="좋아"),
    ]).model_dump_json()
    models = _FakeModels(reply)
    conv = await GeminiCaptureReader(_FakeClient(models)).read(b"\x89PNG\r\n\x1a\n", "image/png")
    assert [(u.speaker, u.text) for u in conv.utterances] == [("민준", "볼래?"), (ME, "좋아")]
    assert models.calls[0][2].response_mime_type == "application/json"
