"""로컬 개발용 테스트 계정 7·8·9 (docs/verification.md: 7·8 매칭 참여자, 9 비참여자).

실행: docker compose exec api python -m scripts.seed_test_users
"""
import asyncio

import bcrypt
from sqlalchemy import text

from app.db import engine

TEST_ACCOUNTS = [
    {"id": 7, "email": "tester7@example.com", "nickname": "테스터7", "password": "lon-test-7"},
    {"id": 8, "email": "tester8@example.com", "nickname": "테스터8", "password": "lon-test-8"},
    {"id": 9, "email": "tester9@example.com", "nickname": "테스터9", "password": "lon-test-9"},
]


async def seed() -> None:
    async with engine.begin() as conn:
        for a in TEST_ACCOUNTS:
            await conn.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, nickname) "
                    "VALUES (:id, :email, :password_hash, :nickname) ON CONFLICT DO NOTHING"
                ),
                {
                    "id": a["id"],
                    "email": a["email"],
                    "nickname": a["nickname"],
                    "password_hash": bcrypt.hashpw(a["password"].encode(), bcrypt.gensalt()).decode(),
                },
            )
        # 고정 id 를 넣었으므로 시퀀스를 뒤로 맞춘다
        await conn.execute(text("SELECT setval(pg_get_serial_sequence('users', 'id'), (SELECT MAX(id) FROM users))"))
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
