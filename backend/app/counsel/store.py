"""PostgreSQL session ownership and Redis turn-boundary checkpoints."""
import json
import os
from uuid import UUID, uuid4

from sqlalchemy import func, select, update

from app.analysis.models import Analysis
from app.db import SessionLocal, redis

from .graph import Exchange
from .models import CounselSession

TTL = int(os.getenv("COUNSEL_TTL_SECONDS", "86400"))


class CounselError(Exception):
    def __init__(self, status: int, code: str):
        self.status = status
        self.code = code


async def save_session(session: CounselSession) -> None:
    async with SessionLocal.begin() as db:
        if session.analysis_id:
            # Serialize the link with B's deleting transition. A cleanup that
            # has already scanned the sessions must never miss a new link.
            status = await db.scalar(select(Analysis.status).where(
                Analysis.id == session.analysis_id, Analysis.owner_id == session.owner_id,
            ).with_for_update(read=True))
            if status != "ready":
                raise CounselError(404, "ANALYSIS_NOT_FOUND")
        db.add(session)


async def detach_counsel(owner_id: int, analysis_id: UUID) -> None:
    linked = (
        CounselSession.owner_id == owner_id,
        CounselSession.analysis_id == analysis_id,
    )
    async with SessionLocal.begin() as db:
        ids = list(await db.scalars(
            update(CounselSession).where(*linked).values(invalidated_at=func.now())
            .returning(CounselSession.id)
        ))
    if not ids:
        return
    for sid in ids:
        checkpoint = Checkpoint(owner_id, sid)
        await redis.delete(checkpoint.key, checkpoint.lock)
    async with SessionLocal.begin() as db:
        await db.execute(update(CounselSession).where(*linked).values(analysis_id=None))


async def load_session(owner: int, session_id: UUID) -> CounselSession | None:
    async with SessionLocal() as db:
        return await db.scalar(select(CounselSession).where(
            CounselSession.id == session_id,
            CounselSession.owner_id == owner,
            CounselSession.invalidated_at.is_(None),
        ))


# Commit the ordered exchange and its replay index together. A timed-out worker
# cannot overwrite a successor, even when the old request finishes late.
_COMMIT = """
if redis.call('GET', KEYS[2]) ~= ARGV[1] then return 0 end
if redis.call('EXISTS', KEYS[1]) == 0 then return 0 end
redis.call('HSET', KEYS[1], 'history', ARGV[2], ARGV[3], ARGV[4])
redis.call('EXPIRE', KEYS[1], ARGV[5])
return 1
"""
_RELEASE = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""


class Checkpoint:
    def __init__(self, owner: int, session_id: UUID):
        self.key = f"counsel:{{{owner}:{session_id}}}"
        self.lock = self.key + ":lock"
        self.token = uuid4().hex

    async def initialize(self, demo: bool):
        async with redis.pipeline() as pipe:
            pipe.hset(self.key, mapping={"history": "[]", "demo": int(demo)})
            pipe.expire(self.key, TTL)
            await pipe.execute()

    async def __aenter__(self):
        if not await redis.set(self.lock, self.token, nx=True, ex=60):
            raise CounselError(409, "TURN_IN_PROGRESS")
        return self

    async def __aexit__(self, *_):
        await redis.eval(_RELEASE, 1, self.lock, self.token)

    async def replay(self, turn_id: str) -> Exchange | None:
        value = await redis.hget(self.key, "turn:" + turn_id)
        return json.loads(value) if value else None

    async def read(self, turn_id: str):
        history, demo, saved = await redis.hmget(self.key, "history", "demo", "turn:" + turn_id)
        if history is None:
            raise CounselError(410, "SESSION_EXPIRED")
        return json.loads(history), demo == "1", json.loads(saved) if saved else None

    async def commit(self, turn_id: str, history: list[Exchange], exchange: Exchange) -> None:
        # Keep the initial situation and the latest context in the graph window.
        window = history[:1] + history[1:][-8:] + [exchange]
        committed = await redis.eval(
            _COMMIT, 2, self.key, self.lock, self.token,
            json.dumps(window, ensure_ascii=False), "turn:" + turn_id,
            json.dumps(exchange, ensure_ascii=False), TTL,
        )
        if not committed:
            raise CounselError(409, "TURN_LEASE_LOST")
