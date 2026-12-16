"""WebSocket 연결용 JWT 인증 헬퍼."""
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import jwt
from fastapi import WebSocket

from app.auth import ALGORITHM
from app.config import JWT_SECRET
from app.db import SessionLocal
from app.models import User


@dataclass(frozen=True)
class WsAuthResult:
    user: User
    exp: float | None


UserLoader = Callable[[int], Awaitable[User | None]]
WsAuthenticator = Callable[[WebSocket], Awaitable[WsAuthResult | None]]


async def _load_user_from_db(user_id: int) -> User | None:
    async with SessionLocal() as db:
        return await db.get(User, user_id)


async def authenticate_ws_connection(
    websocket: WebSocket,
    *,
    user_loader: UserLoader = _load_user_from_db,
) -> WsAuthResult | None:
    auth_header = websocket.headers.get("authorization", "")
    scheme, _, token = auth_header.strip().partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None

    try:
        payload = jwt.decode(token.strip(), JWT_SECRET, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
        exp = float(payload["exp"]) if "exp" in payload else None
    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
        return None

    user = await user_loader(user_id)
    if user is None:
        return None
    return WsAuthResult(user=user, exp=exp)
