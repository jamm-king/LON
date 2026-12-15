"""C 담당 · 채팅방·메시지·WebSocket. 경로는 docs/contracts.md 기준으로 /v1 아래에 추가한다."""
from fastapi import APIRouter

router = APIRouter(prefix="/v1", tags=["messenger"])
