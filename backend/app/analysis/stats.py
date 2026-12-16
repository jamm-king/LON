"""화자별 통계와 통계 기반 호감 점수."""
import re
from datetime import timedelta

from .kakao import Conversation

NEW_TOPIC_GAP = timedelta(hours=6)
_QUESTION = re.compile(r"(\?|까$|니$|냐$|래$|어때$|볼래$|할래$|어때요$|까요$)")
_LAUGH = re.compile(r"(ㅋㅋ|ㅎㅎ|하하|호호)")


def _is_question(text: str) -> bool:
    return bool(_QUESTION.search(text.strip()))


def compute_stats(conv: Conversation, labels: dict[str, str]) -> dict:
    """화자별 집계 (이름 대신 이름표)."""
    per: dict[str, dict] = {
        s: {
            "label": labels[s],
            "message_count": 0,
            "char_count": 0,
            "question_count": 0,
            "laugh_count": 0,
            "initiations": 0,
            "reply_seconds": [],
        }
        for s in conv.speakers
    }
    prev = None
    for u in conv.utterances:
        row = per[u.speaker]
        row["message_count"] += 1
        row["char_count"] += len(u.text)
        row["question_count"] += int(_is_question(u.text))
        row["laugh_count"] += len(_LAUGH.findall(u.text))
        starts_topic = prev is None or (
            u.sent_at is not None and prev.sent_at is not None
            and u.sent_at - prev.sent_at >= NEW_TOPIC_GAP
        )
        if starts_topic:
            row["initiations"] += 1
        elif (
            prev.speaker != u.speaker
            and u.sent_at is not None and prev.sent_at is not None
        ):
            row["reply_seconds"].append(max(0, (u.sent_at - prev.sent_at).total_seconds()))
        prev = u

    speakers = []
    for s in conv.speakers:
        row = per.pop(s)
        replies = row.pop("reply_seconds")
        row["avg_reply_seconds"] = round(sum(replies) / len(replies)) if replies else None
        speakers.append(row)
    return {"message_count": len(conv.utterances), "speakers": speakers}


def _speed(avg_seconds: int | None) -> float:
    if avg_seconds is None:
        return 0.5
    if avg_seconds <= 600:
        return 1.0
    return max(0.0, 1 - (avg_seconds - 600) / (6 * 3600 - 600))


def stat_interest_score(stats: dict, partner_label: str) -> int:
    """통계만으로 낸 0~100 점.

    균형 30 · 먼저 말 걸기 25 · 질문 20 · 웃음 10 · 답장 속도 15.
    """
    rows = stats["speakers"]
    partner = next((r for r in rows if r["label"] == partner_label), None)
    others = [r for r in rows if r["label"] != partner_label]
    if partner is None or not others:
        return 0
    me = others[0]
    p_msgs = partner["message_count"]
    balance = min(p_msgs / me["message_count"], 1.0) if me["message_count"] else 0.0
    total_init = partner["initiations"] + me["initiations"]
    initiative = partner["initiations"] / total_init if total_init else 0.0
    question = min(partner["question_count"] / max(p_msgs, 1) * 2, 1.0)
    warmth = min(partner["laugh_count"] / max(p_msgs, 1) * 2, 1.0)
    speed = _speed(partner["avg_reply_seconds"])
    score = 100 * (0.3 * balance + 0.25 * initiative + 0.2 * question + 0.1 * warmth + 0.15 * speed)
    return max(0, min(100, round(score)))
