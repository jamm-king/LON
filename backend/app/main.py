from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.auth import router as auth_router
from app.db import Base, engine, redis


@asynccontextmanager
async def lifespan(app: FastAPI):
    # shortcut: create_all 은 기존 테이블의 컬럼 변경을 반영하지 못함, 스키마가 자주 바뀌기 시작하면 Alembic 도입
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
    yield
    await redis.aclose()
    await engine.dispose()


app = FastAPI(title="LON API", lifespan=lifespan)
app.include_router(auth_router)


@app.get("/health")
async def health():
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    await redis.ping()
    return {"db": "ok", "redis": "ok"}
