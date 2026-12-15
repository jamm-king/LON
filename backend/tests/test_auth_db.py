from uuid import uuid4

import pytest

pytestmark = pytest.mark.db


async def test_signup_login_me_roundtrip(client):
    email = f"T{uuid4().hex[:8]}@Example.com"
    password = "password-123"

    r1 = await client.post("/auth/signup", json={"email": email, "password": password, "nickname": "테스터"})
    assert r1.status_code == 201
    assert r1.json()["email"] == email.lower()

    r_dup = await client.post("/auth/signup", json={"email": email.upper(), "password": password, "nickname": "중복"})
    assert r_dup.status_code == 409

    r_login = await client.post("/auth/login", json={"email": email.upper(), "password": password})
    assert r_login.status_code == 200
    token = r_login.json()["access_token"]

    r_me = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r_me.status_code == 200
    assert r_me.json()["email"] == email.lower()
