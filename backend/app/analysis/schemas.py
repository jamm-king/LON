"""판독 API · 내부 함수 · AI 출력 형식 (docs/contracts.md)."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

AnalysisKind = Literal["interest", "dispute"]
VisibleStatus = Literal["queued", "processing", "ready", "failed"]
HintKind = Literal["place", "gift"]


class Hint(BaseModel):
    kind: HintKind
    keyword: str = Field(min_length=1, max_length=50)


class Clue(BaseModel):
    title: str = Field(min_length=1, max_length=60)
    detail: str = Field(min_length=1, max_length=200)
    speaker: int | None = Field(default=None, ge=0, le=1)


class Report(BaseModel):
    kind: AnalysisKind
    explanation: str
    score: int | None = None
    shares: list[int] | None = None
    clues: list[Clue] = []
    stats: dict = {}


class AnalysisAccepted(BaseModel):
    id: UUID
    status: Literal["queued"] = "queued"


class AnalysisDeleted(BaseModel):
    id: UUID
    status: Literal["deleting"] = "deleting"


class AnalysisOut(BaseModel):
    id: UUID
    status: VisibleStatus
    report: Report | None = None
    hints: list[Hint] | None = None
    code: str | None = None


class KatalkSummarySchema(BaseModel):
    """B → A 상담 초기 맥락."""

    analysis_id: UUID
    summary: str


class ChunkHit(BaseModel):
    ordinal: int
    content: str
    distance: float


class _AiBase(BaseModel):
    model_config = ConfigDict(extra="ignore")

    summary: str = Field(min_length=1, max_length=800)
    explanation: str = Field(min_length=1, max_length=120)
    clues: list[Clue] = Field(default_factory=list, max_length=3)
    hints: list[Hint] = Field(default_factory=list, max_length=2)


class AiInterest(_AiBase):
    """호감도 AI 해석."""

    score: int = Field(ge=0, le=100)


class AiDispute(_AiBase):
    """다툼 AI 판결."""

    shares: list[int] = Field(min_length=2, max_length=2)

    @field_validator("shares")
    @classmethod
    def _sum_100(cls, v: list[int]) -> list[int]:
        if any(x < 0 or x > 100 for x in v) or sum(v) != 100:
            raise ValueError("shares must be two values in 0..100 summing to 100")
        return v


class CaptureMessage(BaseModel):
    side: Literal["me", "other"]
    speaker: str | None = None
    text: str


class CaptureReading(BaseModel):
    """캡처 OCR 결과."""

    readable: bool
    partner_name: str | None = None
    messages: list[CaptureMessage] = []
