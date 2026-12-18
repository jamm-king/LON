"""C calls this only after room authorization and confirmation of selected messages."""
from collections.abc import Mapping, Sequence
from typing import Any

from .graph import recommendation
from .store import CounselError


def _field(message: Any, name: str) -> Any:
    if isinstance(message, Mapping):
        return message.get(name)
    return getattr(message, name, None)


async def advise(actor_id: int, messages: Sequence[Any]) -> str:
    """Return private advice without reading or changing any counseling session."""
    if not messages:
        raise CounselError(422, "INVALID_INPUT")
    texts = []
    rooms = set()
    for message in messages:
        sender = _field(message, "sender_id")
        text = _field(message, "text")
        if type(sender) is not int or not isinstance(text, str) or not text.strip():
            raise CounselError(422, "INVALID_INPUT")
        rooms.add(str(_field(message, "room_id")))
        texts.append(text.strip())
    if len(rooms) != 1:
        raise CounselError(422, "INVALID_INPUT")
    intro = "내가 보낸 말에 이어 " if sender == actor_id else "상대의 말에 답하기 전에 "
    return intro + "지금 원하는 게 무엇인지 생각해 보세요. " + recommendation(texts)
