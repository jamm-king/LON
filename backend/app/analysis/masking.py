"""AI 전달 · 저장 전에 개인 정보를 가린다."""
import re

from .kakao import Conversation

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[이메일]"),
    (re.compile(r"(?<!\d)01[016789][-. ]?\d{3,4}[-. ]?\d{4}(?!\d)"), "[전화번호]"),
    (re.compile(r"(?<!\d)0\d{1,2}-\d{3,4}-\d{4}(?!\d)"), "[전화번호]"),
    (re.compile(r"(?<!\d)\d{2,6}-\d{2,6}-\d{2,8}(?:-\d{1,6})?(?!\d)"), "[계좌번호]"),
    (re.compile(r"(?<!\d)\d{10,16}(?!\d)"), "[번호]"),
)

PARTNER = "상대"
ME = "나"
FIRST = "첫 번째 화자"
SECOND = "두 번째 화자"


def mask_text(text: str, names: dict[str, str] | None = None) -> str:
    """번호 · 메일 · 이름 가리기."""
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    for name, label in sorted((names or {}).items(), key=lambda kv: -len(kv[0])):
        if len(name) >= 2:
            text = text.replace(name, label)
    return text


def speaker_labels(conv: Conversation, style: str) -> dict[str, str]:
    """화자 이름 → 이름표.

    style "relation" 은 상대 · 나, "order" 는 첫 번째 · 두 번째 화자.
    """
    speakers = conv.speakers
    if style == "relation" and len(speakers) == 2:
        partner = conv.partner if conv.partner in speakers else speakers[0]
        return {s: PARTNER if s == partner else ME for s in speakers}
    ordered = [FIRST, SECOND]
    return {
        s: ordered[i] if i < len(ordered) else f"화자{i + 1}"
        for i, s in enumerate(speakers)
    }


def labeled_lines(conv: Conversation, labels: dict[str, str]) -> list[str]:
    """가린 대화 줄 목록."""
    return [
        f"{labels[u.speaker]}: {mask_text(u.text, labels)}"
        for u in conv.utterances
    ]
