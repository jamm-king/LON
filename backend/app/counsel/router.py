"""A 담당 · 상담·페르소나. 경로는 docs/contracts.md 기준으로 /v1 아래에 추가한다."""
from fastapi import APIRouter

router = APIRouter(prefix="/v1", tags=["counsel"])
