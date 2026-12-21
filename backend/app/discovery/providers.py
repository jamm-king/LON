"""외부 검색 공급자. 원문 대화는 보내지 않고 keyword 만 보낸다.

실제 API 응답은 키가 없어 미검증이다. 시험은 httpx.MockTransport 로 응답 형식을 맞춘다.
"""
import html
import re

import httpx

from . import settings
from .schemas import Card, CardKind

KAKAO_URL = "https://dapi.kakao.com/v2/local/search/keyword.json"
NAVER_URL = "https://openapi.naver.com/v1/search/shop.json"
_TAG = re.compile(r"<[^>]+>")


def _plain(text: str) -> str:
    """네이버 title 의 <b> 강조 태그와 HTML 엔티티를 지운다."""
    return html.unescape(_TAG.sub("", text)).strip()


async def kakao_places(keyword: str, client: httpx.AsyncClient) -> list[Card]:
    response = await client.get(
        KAKAO_URL,
        params={"query": keyword, "size": settings.MAX_CARDS},
        headers={"Authorization": f"KakaoAK {settings.KAKAO_REST_API_KEY}"},
    )
    response.raise_for_status()
    cards = []
    for doc in response.json().get("documents", []):
        # "서울 성동구 성수동2가 1-1" 에서 세 번째 칸이 동 이름이다
        area = (doc.get("address_name") or "").split()
        dong = area[2] if len(area) > 2 else ""
        category = (doc.get("category_name") or "").split(" > ")[-1]
        cards.append(
            Card(
                kind="place",
                title=doc["place_name"],
                subtitle=" · ".join(part for part in (dong, category) if part) or None,
                description=doc.get("road_address_name") or doc.get("address_name") or None,
                url=doc["place_url"],
                lat=float(doc["y"]),
                lng=float(doc["x"]),
            )
        )
    return cards


async def naver_gifts(keyword: str, client: httpx.AsyncClient) -> list[Card]:
    response = await client.get(
        NAVER_URL,
        params={"query": keyword, "display": settings.MAX_CARDS},
        headers={
            "X-Naver-Client-Id": settings.NAVER_CLIENT_ID,
            "X-Naver-Client-Secret": settings.NAVER_CLIENT_SECRET,
        },
    )
    response.raise_for_status()
    cards = []
    for item in response.json().get("items", []):
        price = item.get("lprice")
        category = item.get("category3") or item.get("category2") or item.get("category1") or ""
        cards.append(
            Card(
                kind="gift",
                title=_plain(item["title"]),
                subtitle=" · ".join(part for part in (category, item.get("mallName", "")) if part) or None,
                description=f"최저가 {int(price):,}원" if price and str(price).isdigit() else None,
                url=item["link"],
                image_url=item.get("image") or None,
            )
        )
    return cards


def live_configured(kind: CardKind) -> bool:
    if kind == "place":
        return bool(settings.KAKAO_REST_API_KEY)
    return bool(settings.NAVER_CLIENT_ID and settings.NAVER_CLIENT_SECRET)


async def live_provider(kind: CardKind, keyword: str, transport: httpx.AsyncBaseTransport | None = None) -> list[Card]:
    # 시간 제한은 service.search_cards 가 건다.
    async with httpx.AsyncClient(transport=transport) as client:
        if kind == "place":
            return await kakao_places(keyword, client)
        return await naver_gifts(keyword, client)
