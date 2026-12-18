"""공용 테스트 도구. 다른 모듈 테스트도 client, users, login_as 를 그대로 쓴다."""
import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://lon:lon@localhost:5432/lon")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("JWT_SECRET", "test-secret")

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.auth import get_current_user  # noqa: E402
from app.db import engine, redis  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from scripts.seed_test_users import TEST_ACCOUNTS  # noqa: E402


def pytest_collection_modifyitems(config, items):
    session_loop = pytest.mark.asyncio(loop_scope="session")  # asyncpg 엔진을 한 이벤트 루프에서 공유
    skip_db = pytest.mark.skip(reason="RUN_DB_TESTS=1 일 때만 실행")
    run_db = os.getenv("RUN_DB_TESTS") == "1"
    for item in items:
        if pytest_asyncio.is_async_test(item):
            item.add_marker(session_loop, append=False)
        if "db" in item.keywords and not run_db:
            item.add_marker(skip_db)


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def users() -> dict[int, User]:
    """DB 에 저장하지 않은 테스트 사용자 7·8·9."""
    return {
        a["id"]: User(id=a["id"], email=a["email"], nickname=a["nickname"], password_hash="!")
        for a in TEST_ACCOUNTS
    }


@pytest.fixture
def login_as():
    """login_as(users[7]) 이후 요청은 토큰 없이 7번 사용자로 인증된다."""
    def _login(user: User) -> User:
        app.dependency_overrides[get_current_user] = lambda: user
        return user

    yield _login
    app.dependency_overrides.pop(get_current_user, None)


@pytest_asyncio.fixture(autouse=True)
async def close_test_connections(request):
    # DB tests and Starlette's synchronous TestClient run on different loops.
    # Release pooled connections on the loop that opened them.
    yield
    if request.node.get_closest_marker("db"):
        await redis.aclose()
        await engine.dispose()
