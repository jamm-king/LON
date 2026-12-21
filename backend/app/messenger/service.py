from collections.abc import Sequence
from uuid import UUID

from .exceptions import InvalidInputError, MatchNotFoundError, RoomNotFoundError
from .match_access import ChatPairChecker
from .models import Message, Room
from .repository import MessengerRepository

MESSAGE_PAGE_SIZE = 50
MAX_AI_MESSAGES = 50


class MessengerService:
    """채팅방 개설, 이력 조회, 메시지 저장 업무 규칙."""

    def __init__(self, repo: MessengerRepository, get_chat_pair: ChatPairChecker) -> None:
        self.repo = repo
        self.get_chat_pair = get_chat_pair

    async def _require_room_participant(self, actor_id: int, room_id: UUID) -> Room:
        room = await self.repo.get_room_by_id(room_id)
        if room is None:
            raise RoomNotFoundError("room not found")
        try:
            await self.get_chat_pair(actor_id, room.match_id)
        except MatchNotFoundError as exc:
            raise RoomNotFoundError("room not found") from exc
        return room

    async def verify_room_access(self, actor_id: int, room_id: UUID) -> Room:
        return await self._require_room_participant(actor_id, room_id)

    async def open_room(self, actor_id: int, match_id: UUID) -> tuple[Room, bool]:
        await self.get_chat_pair(actor_id, match_id)
        room, created = await self.repo.get_or_create_room(match_id)
        if not created:
            await self.get_chat_pair(actor_id, room.match_id)
        return room, created

    async def get_room_messages(
        self,
        actor_id: int,
        room_id: UUID,
        after: int = 0,
    ) -> tuple[list[Message], bool]:
        if after < 0:
            raise InvalidInputError("after must be non-negative")
        room = await self._require_room_participant(actor_id, room_id)
        rows = await self.repo.list_messages(
            room.id,
            after=after,
            limit=MESSAGE_PAGE_SIZE + 1,
        )
        has_more = len(rows) > MESSAGE_PAGE_SIZE
        return rows[:MESSAGE_PAGE_SIZE], has_more

    async def save_message(
        self,
        actor_id: int,
        room_id: UUID,
        client_message_id: str,
        text: str,
    ) -> tuple[Message, bool]:
        if not client_message_id.strip() or not text.strip():
            raise InvalidInputError("client_message_id and text must not be blank")
        room = await self._require_room_participant(actor_id, room_id)
        return await self.repo.save_message(room.id, actor_id, client_message_id, text)

    async def get_messages_for_ai(
        self,
        actor_id: int,
        room_id: UUID,
        seqs: Sequence[int],
    ) -> list[Message]:
        if not seqs or len(seqs) > MAX_AI_MESSAGES or any(seq <= 0 for seq in seqs):
            raise InvalidInputError("invalid seqs for ai request")
        unique_seqs = sorted(set(seqs))
        room = await self._require_room_participant(actor_id, room_id)
        messages = await self.repo.get_messages_by_seqs(room.id, unique_seqs)
        if len(messages) != len(unique_seqs):
            raise InvalidInputError("invalid seqs for room")
        return messages
