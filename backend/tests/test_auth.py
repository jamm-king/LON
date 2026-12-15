from app.analysis.router import router as analysis_router
from app.counsel.router import router as counsel_router
from app.discovery.router import router as discovery_router
from app.messenger.router import router as messenger_router


async def test_login_as_overrides_current_user(client, users, login_as):
    login_as(users[7])
    res = await client.get("/auth/me")
    assert res.status_code == 200
    assert res.json() == {"id": 7, "email": "tester7@example.com", "nickname": "테스터7"}


async def test_invalid_token_rejected(client):
    res = await client.get("/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert res.status_code == 401
    assert res.json()["detail"] == "invalid token"


async def test_signup_rejects_password_over_72_bytes(client):
    res = await client.post(
        "/auth/signup",
        json={"email": "long@example.com", "password": "가" * 25, "nickname": "n"},
    )
    assert res.status_code == 422
    assert res.json()["detail"] == "password too long"


def test_module_routers_use_v1_prefix():
    for router in (counsel_router, analysis_router, messenger_router, discovery_router):
        assert router.prefix == "/v1"
