"""B-02 카톡 내보내기 파싱 · 가리기 · 통계."""
from datetime import datetime

import pytest

from app.analysis.kakao import Conversation, Utterance, decode_export, looks_like_kakao_text, parse_kakao_text
from app.analysis.masking import FIRST, ME, PARTNER, SECOND, labeled_lines, mask_text, speaker_labels
from app.analysis.samples import PROMISE_FILES, PROMISE_PARTNER, PROMISE_UTTERANCES, read_sample
from app.analysis.stats import _speed, compute_stats, stat_interest_score


def _parse(name: str) -> Conversation:
    return parse_kakao_text(decode_export(read_sample(name)))


@pytest.mark.parametrize("name", PROMISE_FILES)
def test_three_export_formats_give_same_utterances(name):
    conv = _parse(name)
    assert [(u.speaker, u.text) for u in conv.utterances] == list(PROMISE_UTTERANCES)
    assert conv.partner == PROMISE_PARTNER
    assert conv.speakers == ["민준", "서연"]
    assert conv.utterances[0].sent_at == datetime(2026, 12, 9, 20, 1)
    assert conv.utterances[3].sent_at == datetime(2026, 12, 9, 20, 10)


def test_multiline_message_is_joined():
    text = (
        "--------------- 2026년 1월 2일 금요일 ---------------\n"
        "[가] [오전 9:00] 첫 줄\n둘째 줄\n\n셋째 줄\n"
        "[나나] [오전 9:01] 답\n"
    )
    conv = parse_kakao_text(text)
    assert conv.utterances[0].text == "첫 줄\n둘째 줄\n\n셋째 줄"
    assert conv.utterances[1].text == "답"


def test_android_system_lines_are_skipped():
    text = (
        "2026년 1월 2일 오후 1:00\n"
        "2026년 1월 2일 오후 1:00, 가가님이 들어왔습니다.\n"
        "2026년 1월 2일 오후 1:01, 가가 : 안녕\n"
        "2026년 1월 2일 오후 1:02, 나나 : 반가워\n"
    )
    conv = parse_kakao_text(text)
    assert [(u.speaker, u.text) for u in conv.utterances] == [("가가", "안녕"), ("나나", "반가워")]


@pytest.mark.parametrize(
    ("clock", "expected"),
    [("오전 12:05", (0, 5)), ("오후 12:05", (12, 5)), ("오전 9:30", (9, 30)), ("오후 11:59", (23, 59))],
)
def test_twelve_hour_clock(clock, expected):
    conv = parse_kakao_text(
        f"--------------- 2026년 3월 1일 일요일 ---------------\n[가가] [{clock}] 시각\n"
    )
    stamp = conv.utterances[0].sent_at
    assert (stamp.hour, stamp.minute) == expected


def test_ios_24_hour_format():
    conv = parse_kakao_text("2026. 3. 1. 14:05, 가가 : 안녕\n")
    assert conv.utterances[0].sent_at == datetime(2026, 3, 1, 14, 5)


def test_pc_without_date_line_has_no_time():
    conv = parse_kakao_text("[가가] [오후 2:00] 날짜 없음\n")
    assert conv.utterances[0].sent_at is None


def test_invalid_date_keeps_message_without_time():
    conv = parse_kakao_text("2026년 2월 30일 오후 1:00, 가가 : 이상한 날짜\n")
    assert conv.utterances[0].text == "이상한 날짜"
    assert conv.utterances[0].sent_at is None


def test_mac_csv_export():
    text = 'Date,User,Message\n2026-01-02 09:00:00,"가가","안녕, 잘 지내?"\n2026-01-02 09:01:00,"나나","응"\n'
    conv = parse_kakao_text(text)
    assert [(u.speaker, u.text) for u in conv.utterances] == [("가가", "안녕, 잘 지내?"), ("나나", "응")]
    assert conv.utterances[0].sent_at == datetime(2026, 1, 2, 9, 0)


def test_blank_messages_are_dropped():
    conv = parse_kakao_text("[가가] [오후 2:00] \n[나나] [오후 2:01] 있음\n")
    assert [u.text for u in conv.utterances] == ["있음"]


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "cp949"])
def test_decode_common_encodings(encoding):
    raw = "[가가] [오후 2:00] 안녕".encode(encoding)
    assert decode_export(raw) == "[가가] [오후 2:00] 안녕"


def test_decode_rejects_binary():
    assert decode_export(b"\x00\x01\x02binary") is None


@pytest.mark.parametrize(
    "data",
    [b"", b"hello world", "그냥 메모입니다".encode(), b"\x89PNG\r\n\x1a\n...."],
)
def test_non_kakao_text_is_rejected(data):
    assert looks_like_kakao_text(data) is False


def test_conversation_speakers_keep_first_appearance_order():
    conv = Conversation([Utterance("b", "1"), Utterance("a", "2"), Utterance("b", "3")])
    assert conv.speakers == ["b", "a"]


@pytest.mark.parametrize(
    ("raw", "masked"),
    [
        ("내 번호 010-1234-5678 이야", "내 번호 [전화번호] 이야"),
        ("01012345678로 연락", "[전화번호]로 연락"),
        ("집 02-123-4567", "집 [전화번호]"),
        ("메일 a.b+c@mail.co.kr 로", "메일 [이메일] 로"),
        ("계좌 110-123-456789 보내", "계좌 [계좌번호] 보내"),
        ("카드 1234567890123456", "카드 [번호]"),
        ("오후 2시 3번 출구", "오후 2시 3번 출구"),
    ],
)
def test_mask_personal_numbers(raw, masked):
    assert mask_text(raw) == masked


def test_mask_replaces_speaker_names_but_not_single_letters():
    assert mask_text("민준아 고마워", {"민준": PARTNER, "나": ME}) == "상대아 고마워"


def test_relation_labels_use_header_partner():
    conv = _parse(PROMISE_FILES[0])
    assert speaker_labels(conv, "relation") == {"민준": PARTNER, "서연": ME}


def test_relation_labels_fall_back_to_first_speaker():
    conv = Conversation([Utterance("가가", "1"), Utterance("나나", "2")])
    assert speaker_labels(conv, "relation") == {"가가": PARTNER, "나나": ME}


def test_order_labels_and_extra_speakers():
    conv = Conversation([Utterance("x", "1"), Utterance("y", "2"), Utterance("z", "3")])
    assert speaker_labels(conv, "order") == {"x": FIRST, "y": SECOND, "z": "화자3"}


def test_labeled_lines_hide_names():
    conv = Conversation([Utterance("민준", "서연아 010-1111-2222"), Utterance("서연", "응 민준")])
    lines = labeled_lines(conv, {"민준": PARTNER, "서연": ME})
    assert lines == ["상대: 나아 [전화번호]", "나: 응 상대"]
    assert not any("민준" in ln or "서연" in ln for ln in lines)


def test_stats_for_promise_sample():
    conv = _parse(PROMISE_FILES[0])
    stats = compute_stats(conv, speaker_labels(conv, "relation"))
    partner, me = stats["speakers"]
    assert stats["message_count"] == 4
    assert partner == {
        "label": PARTNER, "message_count": 2, "char_count": 38, "question_count": 2,
        "laugh_count": 0, "initiations": 1, "avg_reply_seconds": 60,
    }
    assert me["label"] == ME and me["laugh_count"] == 1 and me["avg_reply_seconds"] == 240
    assert stat_interest_score(stats, PARTNER) == 90


def test_stats_have_no_real_names():
    conv = _parse(PROMISE_FILES[0])
    stats = compute_stats(conv, speaker_labels(conv, "relation"))
    assert "민준" not in str(stats) and "서연" not in str(stats)


def test_new_topic_after_six_hours_counts_initiation():
    conv = Conversation([
        Utterance("a", "안녕", datetime(2026, 1, 1, 9)),
        Utterance("b", "응", datetime(2026, 1, 1, 9, 5)),
        Utterance("b", "저녁 먹었어?", datetime(2026, 1, 1, 20)),
    ])
    stats = compute_stats(conv, {"a": PARTNER, "b": ME})
    assert [r["initiations"] for r in stats["speakers"]] == [1, 1]
    assert stats["speakers"][1]["avg_reply_seconds"] == 300


def test_stats_without_times_have_no_reply_speed():
    conv = Conversation([Utterance("a", "1"), Utterance("b", "2")])
    stats = compute_stats(conv, {"a": PARTNER, "b": ME})
    assert all(r["avg_reply_seconds"] is None for r in stats["speakers"])


def test_stat_score_bounds_and_missing_partner():
    quiet = {"speakers": [
        {"label": PARTNER, "message_count": 1, "question_count": 0, "laugh_count": 0, "initiations": 0, "avg_reply_seconds": 30000},
        {"label": ME, "message_count": 10, "question_count": 0, "laugh_count": 0, "initiations": 3, "avg_reply_seconds": 10},
    ]}
    assert stat_interest_score(quiet, PARTNER) == 3
    assert stat_interest_score({"speakers": quiet["speakers"][1:]}, PARTNER) == 0


@pytest.mark.parametrize(("seconds", "expected"), [(None, 0.5), (0, 1.0), (600, 1.0), (21600, 0.0), (50000, 0.0)])
def test_reply_speed_curve(seconds, expected):
    assert _speed(seconds) == pytest.approx(expected)


def test_sniff_reads_only_the_head():
    head = read_sample("promise_pc.txt")
    tail = ("\n이 줄은 카톡 형식이 아니다" * 2000).encode()
    assert looks_like_kakao_text(head + tail) is True
    late = ("앞부분 메모\n" * 600).encode() + head
    assert looks_like_kakao_text(late) is False
