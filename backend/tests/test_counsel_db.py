"""Exercise actual PostgreSQL and Redis through the authenticated routes."""
import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import delete

from app.auth import create_token
from app.counsel import service
from app.counsel.models import CounselSession
from app.counsel.store import Checkpoint
from app.db import SessionLocal, redis
from app.models import User


@pytest.mark.db
async def test_live_counsel(client, monkeypatch):
    # Seeded accounts use explicit positive IDs and can be ahead of the sequence.
    owner = -(uuid4().int % 2_000_000_000 + 1)
    async with SessionLocal.begin() as db:
        db.add(User(id=owner, email=f"{uuid4().hex}@example.com", nickname="tester", password_hash="!"))
    keys = []
    try:
        headers = {"Authorization": f"Bearer {create_token(owner)}"}

        async def open_session():
            response = await client.post("/v1/sessions", headers=headers, json={"persona_id": "mongle"})
            assert response.status_code == 201
            sid = response.json()["id"]
            keys.append(Checkpoint(owner, sid).key)
            return f"/v1/sessions/{sid}/turns"

        url = await open_session()
        other = await open_session()
        first = {"turn_id": "one", "text": "동료랑 다퉜어요"}
        second = {"turn_id": "two", "text": "답장을 기다릴까요?"}
        entered = asyncio.Event()
        resume = asyncio.Event()
        original = service.graph.ainvoke

        async def paused(state):
            entered.set()
            await asyncio.wait_for(resume.wait(), 10)
            return await original(state)

        monkeypatch.setattr(service.graph, "ainvoke", paused)
        task = asyncio.create_task(client.post(url, headers=headers, json=first))
        try:
            await asyncio.wait_for(entered.wait(), 5)
            for payload in (first, second):
                conflict = await client.post(url, headers=headers, json=payload)
                assert conflict.status_code == 409
                assert conflict.json()["code"] == "TURN_IN_PROGRESS"
        finally:
            resume.set()
            answer = await task
        assert answer.status_code == 200
        follow = await client.post(url, headers=headers, json=second)
        assert first["text"] in follow.text and second["text"] in follow.text
        assert "event: done" in follow.text
        replay = await client.post(url, headers=headers, json=first)
        assert replay.content == answer.content
        assert await redis.hlen(keys[0]) == 4
        mismatch = await client.post(url, headers=headers, json={**second, "turn_id": "one"})
        assert mismatch.status_code == 409
        isolated = await client.post(other, headers=headers, json=second)
        assert isolated.status_code == 200 and first["text"] not in isolated.text
        await redis.delete(keys[0])
        assert (await client.post(url, headers=headers, json=first)).status_code == 410
    finally:
        for key in keys:
            await redis.delete(key)
        async with SessionLocal.begin() as db:
            await db.execute(delete(CounselSession).where(CounselSession.owner_id == owner))
            await db.execute(delete(User).where(User.id == owner))
