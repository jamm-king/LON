"""B 담당 · 업로드·파싱·판독. 경로는 docs/contracts.md 기준으로 /v1 아래에 추가한다."""
from fastapi import APIRouter

router = APIRouter(prefix="/v1", tags=["analysis"])
