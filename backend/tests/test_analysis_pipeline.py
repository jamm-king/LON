"""T02 · B-04 판독 흐름과 검색 구간, 원본 저장소."""
import pytest

from app.analysis import settings, storage
from app.analysis.ai import HashingEmbedder, RuleBasedModel, cosine_distance
from app.analysis.capture import SampleCaptureReader
from app.analysis.errors import GroupChatUnsupported, InsufficientData, StorageUnavailable
from app.analysis.kakao import Conversation, Utterance, decode_export, parse_kakao_text
from app.analysis.masking import labeled_lines, speaker_labels
from app.analysis.pipeline import analyze, check_conversation, make_windows
from app.analysis.samples import (
    DISPUTE_FILE,
    PROMISE_CAPTURE,
    PROMISE_FILES,
    PROMISE_SEARCH_QUERY,
    PROMISE_SEARCH_SENTENCE,
    read_sample,
)
from app.analysis.storage import LocalObjectStorage, S3ObjectStorage


async def _sources() -> dict[str, Conversation]:
    convs = {name: parse_kakao_text(decode_export(read_sample(name))) for name in PROMISE_FILES}
    convs[PROMISE_CAPTURE] = await SampleCaptureReader().read(read_sample(PROMISE_CAPTURE), "image/png")
    return convs


async def test_t02_text_and_capture_have_same_order_and_count():
    convs = await _sources()
    label_rows = {
        name: [ln.split(": ")[0] for ln in labeled_lines(c, speaker_labels(c, "relation"))]
        for name, c in convs.items()
    }
    assert len({tuple(rows) for rows in label_rows.values()}) == 1
    assert next(iter(label_rows.values())) == ["상대", "나", "상대", "나"]


@pytest.mark.parametrize("source", [*PROMISE_FILES, PROMISE_CAPTURE])
async def test_t02_promise_sentence_is_searchable(source):
    conv = (await _sources())[source]
    outcome = await analyze(conv, "interest", RuleBasedModel(), HashingEmbedder())
    query = (await HashingEmbedder().embed([PROMISE_SEARCH_QUERY]))[0]
    best = min(outcome.chunks, key=lambda c: cosine_distance(c.embedding, query))
    assert PROMISE_SEARCH_SENTENCE in best.content


async def test_same_summary_from_text_and_capture():
    convs = await _sources()
    summaries = {
        (await analyze(c, "interest", RuleBasedModel(), HashingEmbedder())).summary
        for c in convs.values()
    }
    assert len(summaries) == 1
    summary = summaries.pop()
    assert "토요일" in summary and "민준" not in summary and "서연" not in summary


async def test_interest_score_averages_stats_and_ai():
    conv = parse_kakao_text(decode_export(read_sample(PROMISE_FILES[0])))
    outcome = await analyze(conv, "interest", RuleBasedModel(), HashingEmbedder())
    assert outcome.stats["stat_score"] == 90 and outcome.stats["ai_score"] == 60
    assert outcome.score == 75 and outcome.shares is None
    assert outcome.chunks[0].model_key == HashingEmbedder.model_key


async def test_dispute_outcome_uses_first_appearance_order():
    conv = parse_kakao_text(decode_export(read_sample(DISPUTE_FILE)))
    outcome = await analyze(conv, "dispute", RuleBasedModel(), HashingEmbedder())
    assert outcome.score is None
    assert outcome.shares == (57, 43) and sum(outcome.shares) == 100
    assert outcome.chunks[0].content.startswith("첫 번째 화자: 어디야?")


@pytest.mark.parametrize(
    ("utterances", "error"),
    [
        ([("a", "1"), ("b", "2"), ("a", "3")], InsufficientData),
        ([("a", str(i)) for i in range(6)], InsufficientData),
        ([("a", "1"), ("b", "2"), ("c", "3"), ("a", "4")], GroupChatUnsupported),
    ],
)
def test_conversation_checks(utterances, error):
    with pytest.raises(error):
        check_conversation(Conversation([Utterance(s, t) for s, t in utterances]))


@pytest.mark.parametrize("count", [1, 2, 3, 4, 5, 6, 7, 10])
def test_windows_cover_every_line(count):
    lines = [f"l{i}" for i in range(count)]
    windows = make_windows(lines)
    covered = {ln for w in windows for ln in w.split("\n")}
    assert covered == set(lines)
    assert all(len(w.split("\n")) <= settings.CHUNK_SIZE for w in windows)


async def test_local_storage_roundtrip(tmp_path):
    store = LocalObjectStorage(tmp_path)
    await store.put("7/a.txt", b"data", "text/plain")
    assert await store.get("7/a.txt") == b"data"
    await store.delete("7/a.txt")
    await store.delete("7/a.txt")
    with pytest.raises(StorageUnavailable):
        await store.get("7/a.txt")


@pytest.mark.parametrize("key", ["../x", "7/../../x", "", "a\\b", "C:/x"])
async def test_local_storage_rejects_bad_keys(tmp_path, key):
    with pytest.raises(ValueError):
        await LocalObjectStorage(tmp_path).put(key, b"x", "text/plain")


class _Body:
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data


class _FakeS3:
    def __init__(self, fail=False):
        self.objects, self.calls, self.fail = {}, [], fail

    def put_object(self, **kw):
        self.calls.append(("put", kw))
        if self.fail:
            raise RuntimeError("s3 down")
        self.objects[kw["Key"]] = kw["Body"]

    def get_object(self, Bucket, Key):
        return {"Body": _Body(self.objects[Key])}

    def delete_object(self, Bucket, Key):
        self.calls.append(("delete", Key))
        self.objects.pop(Key, None)


async def test_s3_storage_with_fake_client():
    fake = _FakeS3()
    store = S3ObjectStorage("bucket", "analyses/", client=fake)
    await store.put("7/a.png", b"img", "image/png")
    kind, kw = fake.calls[0]
    assert kw["Key"] == "analyses/7/a.png" and kw["ServerSideEncryption"] == "AES256"
    assert await store.get("7/a.png") == b"img"
    await store.delete("7/a.png")
    await store.delete("7/a.png")
    with pytest.raises(StorageUnavailable):
        await store.get("7/a.png")
    with pytest.raises(StorageUnavailable):
        await S3ObjectStorage("b", client=_FakeS3(fail=True)).put("k", b"x", "text/plain")


def test_default_storage_switch(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "S3_BUCKET", "")
    monkeypatch.setattr(settings, "STORAGE_DIR", tmp_path)
    assert isinstance(storage.default_storage(), LocalObjectStorage)
    monkeypatch.setattr(settings, "S3_BUCKET", "lon-private")
    assert isinstance(storage.default_storage(), S3ObjectStorage)
