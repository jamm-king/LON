from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

CardKind = Literal["place", "gift"]


class RecommendationIn(BaseModel):
    """A/B 의 hints 항목 하나를 그대로 받는다. 원문 대화는 받지 않는다."""

    model_config = ConfigDict(extra="forbid")

    kind: CardKind
    keyword: str = Field(min_length=1, max_length=50)


class Card(BaseModel):
    kind: CardKind
    title: str
    url: str
    # 화면 D2·D3 용 보조 문구. 계약 예시에는 없지만 선택 필드라 기존 소비자와 호환된다.
    subtitle: str | None = None
    description: str | None = None
    image_url: str | None = None  # 상품 사진. 장소 공급자는 사진이 없어 생략한다.
    # place 만 좌표를 채우고 gift 는 생략한다 (docs/contracts.md).
    lat: float | None = None
    lng: float | None = None


class RecommendationOut(BaseModel):
    cards: list[Card]


class MatchItem(BaseModel):
    id: UUID
    nickname: str
    can_chat: bool


class MatchesOut(BaseModel):
    items: list[MatchItem]
