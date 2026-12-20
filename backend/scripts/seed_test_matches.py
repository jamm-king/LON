"""로컬 개발용 고정 매칭 (docs/discovery.md 2절). 테스트 계정 시드 다음에 실행한다.

실행: docker compose exec api python -m scripts.seed_test_matches
"""
import asyncio

from sqlalchemy.dialects.postgresql import insert

from app.db import engine
from app.discovery.models import Match
from app.discovery.service import DEMO_MATCHES


async def seed() -> None:
    async with engine.begin() as conn:
        await conn.execute(
            insert(Match)
            .values([{"id": m.id, "user_a": m.user_a, "user_b": m.user_b, "can_chat": m.can_chat} for m in DEMO_MATCHES])
            .on_conflict_do_nothing()
        )
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
