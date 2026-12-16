from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


PersonaId = Literal["ppiyagi", "mongle", "luv-and-not"]


class SessionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    persona_id: PersonaId
    analysis_id: UUID | None = None


class SessionOut(BaseModel):
    id: UUID


class TurnIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    turn_id: str = Field(min_length=1)


class TurnDelta(BaseModel):
    turn_id: str
    text: str


class TurnHint(BaseModel):
    kind: str
    keyword: str


class TurnDone(BaseModel):
    turn_id: str
    hints: list[TurnHint]
