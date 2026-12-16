# D 상세 기획 · 매칭, 추천, 선물

[설계 목차](README.md) · [기능 요구사항](functional-requirements.md) · [API 계약](contracts.md) · [WBS](wbs.md)

D 담당 범위의 결정 초안과 W1D 모의 구현 기준이다. **결정** 표시가 없는 항목은 팀 검토용 제안이다. 합의되면 기능 요구사항, 계약, 검수 문서에 옮긴다.

## 1. 결정할 사항 (WBS 1주차)

### C-05 매칭 성립 조건 제안

| 질문 | 제안 | 이유 |
|---|---|---|
| 누구를 보여주는가 | 이미 아는 사람만. 한쪽이 초대 코드를 보내고 상대가 수락하면 매칭이 생긴다. 낯선 사람 추천은 첫 시연 범위에서 뺀다. | 낯선 사람 매칭은 본인인증, 신고, 청소년 보호 같은 데이팅앱 규제 부담이 크다. |
| 매칭 성립 | 초대 수락 시 matches 행을 만든다. user_a < user_b 로 저장한다. | 테이블 명세의 CHECK 와 같다. |
| can_chat | 수락 직후 true. 한쪽이 차단하거나 연결을 끊으면 false 로 바꾸고 updated_at 을 갱신한다. | C 는 get_chat_pair 결과만 보고 방 개설·전송을 막는다. |
| 재매칭 | 끊은 뒤 다시 초대하면 새 매칭 행을 만든다. 이전 방은 열지 않는다. | 사용자 쌍에 영구 유일 제약을 걸지 않는 테이블 명세와 맞는다. |

### C-06 선물 전달 방식 제안

첫 시연은 **추천 카드의 외부 상품 링크 공유**까지만 지원한다. 앱 내 결제, 배송, 가상 선물은 범위에서 뺀다. 결제·PG 연동과 미성년자 결제 제한이 필요해 6주 일정에 넣기 어렵다. D3 선물 화면에는 "가격과 재고는 판매처에서 확인해 주세요"를 표시한다.

## 2. W1D 모의 구현

### 서버 `backend/app/discovery`

| 파일 | 내용 |
|---|---|
| schemas.py | RecommendationIn(kind, keyword), Card, RecommendationOut, MatchItem, MatchesOut |
| service.py | search_cards, list_matches, get_chat_pair, 합성 데이터 |
| router.py | POST /v1/recommendations, GET /v1/matches |

- 오류 본문은 `{"code","trace_id"}` 이다. 401 UNAUTHENTICATED, 422 INVALID_INPUT, 503 RECOMMENDATION_UNAVAILABLE.
- keyword 는 1~50자다. 계약에 없는 필드(예: 원문 text)는 422 로 거부한다.
- 공급자 응답은 3초에서 끊는다(NF-05). 시험용 키워드 `지연 시연`은 10초 지연, `장애 시연`은 공급자 오류를 재현한다.

| 합성 키워드 | 결과 |
|---|---|
| place · 성수동 디저트 | 오후의 정원 카드 1장, 좌표 포함 |
| gift · 화해 꽃다발 | 봄빛 미니 꽃다발 카드 1장, 좌표 없음 |
| 그 외, 또는 종류가 다른 조합 | 빈 배열 |

### 카드 필드 제안

계약 예시의 kind, title, lat, lng, url 에 선택 필드 **subtitle**(D2의 "성수동 · 디저트 카페")과 **description**(D3 본문)을 더했다. 선택 필드라 기존 소비자와 호환된다. 시안의 사진은 공급자 확정 후 image_url 로 추가한다.

### 매칭과 get_chat_pair

ID 는 C 의 `messenger/match_access.py` 고정 매칭과 같다. 9 는 모든 매칭의 비참여자다.

| 매칭 ID | 참여자 | can_chat |
|---|---|---|
| 11111111-1111-4111-8111-111111111111 | 7, 8 | true |
| 22222222-2222-4222-8222-222222222222 | 7, 8 | false |
| 33333333-3333-4333-8333-333333333333 | 7, 8 | true (서로 다른 두 방 시험용) |

`get_chat_pair(actor_id: int, match_id: UUID) -> tuple[int, int]`

| 경우 | 결과 | C 응답 |
|---|---|---|
| 참여자, can_chat 참 | (user_a, user_b) | 방 개설·접속 |
| 없는 매칭 또는 비참여자 | `MatchNotFound` | 404 |
| 참여자, can_chat 거짓 | `ChatNotAllowed` | 403 |

비참여자에게는 매칭이 있는지도 알리지 않으려고 404 하나로 묶는다. D 는 C 의 예외를 가져오지 않는다(의존 방향 C → D). C 는 `match_access.py` 의 `TODO(W2D)` 자리에서 아래처럼 바꾸면 된다.

```python
from app.discovery import service as discovery


async def default_get_chat_pair(actor_id: int, match_id: UUID) -> tuple[int, int]:
    try:
        return await discovery.get_chat_pair(actor_id, match_id)
    except discovery.MatchNotFound as exc:
        raise MatchNotFoundError("match not found") from exc
    except discovery.ChatNotAllowed as exc:
        raise ChatNotAllowedError("chat not allowed") from exc
```

지금은 메모리 고정값이다. matches 테이블이 생기면 같은 시그니처로 DB 를 조회한다.

### Flutter `frontend/lib/features/discovery`

| 파일 | 화면 | 넣는 쪽 |
|---|---|---|
| match_list.dart | D1 `MatchList(onOpenRoom: ...)` | C 의 메신저 탭. onOpenRoom 에서 POST /v1/rooms 후 C4 로 이동 |
| recommendation_cards.dart | D2 `RecommendationCards(hints: ...)` | A2, B3 본문 아래 한 줄 |
| recommendation_detail_screen.dart | D3 장소·선물 상세 | D2 카드를 누르면 열림 |
| discovery_client.dart | 서버와 같은 합성 응답 | - |

- D2 는 키워드별로 불러온다. 로딩, 빈 결과, 실패(다시 검색)를 따로 표시하고 한 키워드의 실패가 다른 카드와 본문을 지우지 않는다.
- D1 은 로딩, 빈 목록, 통신 실패(다시 시도)를 구분한다. can_chat 이 거짓이면 대화 시작 버튼을 끈다.
- 지도와 외부 링크 열기 패키지가 아직 없어 D3 는 위치 자리와 링크 복사로 대신한다.

### 시험

```powershell
# backend
python -m pytest tests/test_discovery.py
# frontend
dart run test/discovery/discovery_client_test.dart
```

## 3. 공용 파일 변경 예정 (별도 작은 PR)

| 변경 | 파일 | 확인할 사람 |
|---|---|---|
| matches 모델과 마이그레이션 | app/discovery/models.py, migrations/versions/0003 (C 의 0002_messenger_rooms_messages 다음), migrations/env.py import 한 줄 | C (rooms.match_id FK 추가), B (리비전 순서) |
| 외부 검색용 HTTP 클라이언트 | backend/requirements.txt 에 httpx | 전원 |
| 지도와 링크 열기 | frontend/pubspec.yaml, pubspec.lock | 전원 |
| D1 진입 | features/messenger/messenger_screen.dart | C |
| D2 삽입 | A2, B3 화면 | A, B |
