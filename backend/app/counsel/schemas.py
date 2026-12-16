from pydantic import BaseModel, ConfigDict, Field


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
