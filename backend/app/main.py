from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.analysis.router import router as analysis_router
from app.auth import router as auth_router
from app.counsel.router import router as counsel_router
from app.db import engine, redis
from app.discovery.router import router as discovery_router
from app.messenger.router import router as messenger_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 스키마는 Alembic(backend/migrations)으로 관리한다. 서버 시작 전에 alembic upgrade head 가 실행된다.
    yield
    await redis.aclose()
    await engine.dispose()


app = FastAPI(title="LON API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:7357", "http://127.0.0.1:7357"],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(auth_router)

# 모듈 라우터: 각 담당자는 자기 router.py 에만 경로를 추가한다.
app.include_router(counsel_router)
app.include_router(analysis_router)
app.include_router(messenger_router)
app.include_router(discovery_router)


@app.get("/health")
async def health():
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    await redis.ping()
    return {"db": "ok", "redis": "ok"}
