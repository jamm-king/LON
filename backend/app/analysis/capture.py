"""대화 캡처 → 발화 목록 (B-03)."""
import hashlib
from typing import Protocol

from . import settings
from .ai import gemini_json, _gemini_client
from .errors import UnreadableCapture
from .kakao import Conversation, Utterance
from .masking import ME, PARTNER
from .schemas import CaptureReading

IMAGE_TYPES = {
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
}


def sniff_image(data: bytes) -> str | None:
    """그림 형식 (png · jpeg · webp)."""
    for magic, mime in IMAGE_TYPES.items():
        if data.startswith(magic):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def reading_to_conversation(reading: CaptureReading) -> Conversation:
    """OCR 결과 → 대화."""
    texts = [m for m in reading.messages if m.text.strip()]
    if not reading.readable or not texts:
        raise UnreadableCapture("capture unreadable")
    partner = (reading.partner_name or "").strip() or PARTNER
    utterances = [
        Utterance(
            speaker=ME if m.side == "me" else ((m.speaker or "").strip() or partner),
            text=m.text.strip(),
        )
        for m in texts
    ]
    return Conversation(utterances, partner=partner, source_type="image")


class CaptureReader(Protocol):
    async def read(self, data: bytes, mime: str) -> Conversation: ...


class SampleCaptureReader:
    """합성 캡처만 아는 고정 OCR."""

    def __init__(self, known: dict[str, CaptureReading] | None = None) -> None:
        if known is None:
            from .samples import known_captures

            known = known_captures()
        self.known = known

    async def read(self, data: bytes, mime: str) -> Conversation:
        reading = self.known.get(hashlib.sha256(data).hexdigest())
        if reading is None:
            raise UnreadableCapture("unknown capture")
        return reading_to_conversation(reading)


_OCR_PROMPT = """카카오톡 대화 캡처를 읽어 JSON 으로 돌려줘.
- 오른쪽(노란 말풍선)은 side "me", 왼쪽은 side "other".
- 왼쪽 말풍선 위의 이름은 speaker, 화면 위쪽 대화방 이름은 partner_name.
- 위에서 아래 순서 그대로, 말풍선 하나가 messages 하나.
- 글자가 흐리거나 누가 보냈는지 구분할 수 없으면 readable 을 false 로.
- 시간, 읽음 숫자, 날짜 구분선은 넣지 않는다."""


class GeminiCaptureReader:
    """Gemini 로 캡처 읽기 (무료 등급)."""

    def __init__(self, client=None) -> None:
        self._client = client

    async def read(self, data: bytes, mime: str) -> Conversation:
        from google.genai import types

        client = self._client or _gemini_client()
        contents = [types.Part.from_bytes(data=data, mime_type=mime), _OCR_PROMPT]
        reading = await gemini_json(client, contents, CaptureReading)
        return reading_to_conversation(reading)


def default_capture_reader() -> CaptureReader:
    """설정에 맞는 OCR."""
    return GeminiCaptureReader() if settings.AI_PROVIDER == "gemini" else SampleCaptureReader()
