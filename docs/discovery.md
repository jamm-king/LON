# D 상세 기획 · 매칭, 추천, 선물

[설계 목차](README.md) · [기능 요구사항](functional-requirements.md) · [API 계약](contracts.md) · [WBS](wbs.md)

D 담당 범위의 결정 초안과 구현 기준이다. **결정** 표시가 없는 항목은 팀 검토용 제안이다. 합의되면 기능 요구사항, 계약, 검수 문서에 옮긴다.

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

## 2. 구현 (W1D~W4D)

### 서버 `backend/app/discovery`

| 파일 | 내용 |
|---|---|
| models.py | `Match` (matches 테이블, 마이그레이션 `0005_discovery`) |
| schemas.py | RecommendationIn(kind, keyword), Card, RecommendationOut, MatchItem, MatchesOut |
| service.py | search_cards, list_matches, get_chat_pair, 합성 추천과 고정 매칭 |
| providers.py | 카카오 로컬(장소), 네이버 쇼핑(선물) 검색 |
| settings.py | `DISCOVERY_PROVIDER`, 공급자 키 |
| router.py | POST /v1/recommendations, GET /v1/matches |

- 오류 본문은 `{"code","trace_id"}` 이다. 401 UNAUTHENTICATED, 422 INVALID_INPUT, 503 RECOMMENDATION_UNAVAILABLE.
- keyword 는 1~50자다. 계약에 없는 필드(예: 원문 text)는 422 로 거부한다. 외부 공급자에는 keyword 만 보낸다.
- 공급자 응답은 3초에서 끊는다(NF-05). 시험용 키워드 `지연 시연`은 10초 지연, `장애 시연`은 공급자 오류를 재현한다.

### 추천 공급자

| 설정 | 동작 |
|---|---|
| `DISCOVERY_PROVIDER=demo` (기본) | 아래 합성 결과 |
| `DISCOVERY_PROVIDER=live` + `KAKAO_REST_API_KEY` | 장소를 카카오 로컬 키워드 검색으로. 좌표, 동 이름·분류, 도로명 주소, 카카오맵 링크 |
| `DISCOVERY_PROVIDER=live` + `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET` | 선물을 네이버 쇼핑 검색으로. 상품명, 분류·판매처, 최저가, 사진, 상품 링크 |

live 여도 키가 없는 종류는 합성 결과를 쓴다. **실제 API 호출은 키가 없어 검증하지 않았다.** 응답 형식은 각 API 문서 기준으로 MockTransport 시험만 했다. 키를 받으면 `.env` 에 넣고 결과를 확인한다.

| 합성 키워드 | 결과 |
|---|---|
| place · 성수동 디저트 | 오후의 정원 카드 1장, 좌표 포함 |
| gift · 화해 꽃다발 | 봄빛 미니 꽃다발 카드 1장, 좌표 없음 |
| 그 외(예: B 가 만드는 `홍대 데이트`), 또는 종류가 다른 조합 | 빈 배열 |

### 카드 필드

계약 예시의 kind, title, lat, lng, url 에 선택 필드 **subtitle**(D2의 "성수동 · 디저트 카페"), **description**(D3 본문), **image_url**(상품 사진, 장소는 없음)을 더했다. 선택 필드라 기존 소비자와 호환된다.

### 매칭과 get_chat_pair

matches 행은 아직 앱에서 만들지 않는다. C-05(초대 코드) 합의 전까지 아래 고정 매칭을 시드한다. ID 는 C 의 시험용 `default_get_chat_pair` 와 같다. 9 는 모든 매칭의 비참여자다.

```powershell
docker compose exec api python -m scripts.seed_test_users
docker compose exec api python -m scripts.seed_test_matches
```

| 매칭 ID | 참여자 | can_chat |
|---|---|---|
| 11111111-1111-4111-8111-111111111111 | 7, 8 | true |
| 22222222-2222-4222-8222-222222222222 | 7, 8 | false |
| 33333333-3333-4333-8333-333333333333 | 7, 8 | true (서로 다른 두 방 시험용) |

`get_chat_pair(actor_id: int, match_id: UUID) -> tuple[int, int]` 은 matches 테이블을 읽는다. C 는 세션 없이 부르므로 함수가 자체 세션을 연다.

| 경우 | 결과 | C 응답 |
|---|---|---|
| 참여자, can_chat 참 | (user_a, user_b) | 방 개설·접속 |
| 없는 매칭 또는 비참여자 | `MatchNotFound` | 404 MATCH_NOT_FOUND |
| 참여자, can_chat 거짓 | `ChatNotAllowed` | 403 CHAT_NOT_ALLOWED |

비참여자에게는 매칭이 있는지도 알리지 않으려고 404 하나로 묶는다. D 는 C 의 예외를 가져오지 않는다(의존 방향 C → D). C 의 `messenger/match_access.py` 의 `discovery_checker(db)` 가 메신저 요청 세션을 그대로 넘겨 확인한다(커넥션 하나, 같은 트랜잭션). `router.get_chat_pair_checker` 는 `get_db` 세션으로, WebSocket 은 메시지마다 여는 세션으로 이것을 만든다. C 의 시험은 지금처럼 `default_get_chat_pair` 를 주입해 DB 없이 돈다.

### Flutter `frontend/lib/features/discovery`

| 파일 | 화면 | 연결 |
|---|---|---|
| match_list.dart | D1 `MatchTab` (머리말 + 로그인 + 목록), `MatchList` | 메신저 탭 첫 화면 (`messenger_screen.dart`) |
| recommendation_cards.dart | D2 `RecommendationCards(hints:, client:)` | A2 상담 답변과 B3 판독 결과 하단에서 같은 로그인 토큰 사용 |
| recommendation_detail_screen.dart | D3 장소·선물 상세 | D2 카드를 누르면 열림 |
| discovery_client.dart | 서버 또는 합성 응답 | `--dart-define=COUNSEL_API_URL` 이 있고 로그인했으면 서버 |

- D1 은 로딩, 빈 목록, 통신 실패(다시 시도)를 구분한다. can_chat 이 거짓이면 대화 시작 버튼을 끈다. 대화 시작은 C 의 `POST /v1/rooms` 를 부르고, 403·404 면 목록을 다시 불러온다(UC-07). C4 화면이 없어 지금은 방이 열렸다는 안내만 한다. C 는 `MatchTab(onRoomOpened: ...)` 로 대화방 이동을 연결한다.
- A2는 완료된 턴의 SSE `done.hints`만 사용한다. 상담 서버는 현재 질문과 직전 입력, 연결된 판독 요약에서 추천 맥락을 확인하고 정해진 검색어만 전달한다. 같은 턴을 재생하면 저장한 추천도 복원한다.
- 서버 상담에서 “성수동 카페 추천해 줘” 또는 “화해 선물로 뭘 줄까요?”를 입력한다. 합성 공급자에서는 각각 “오후의 정원”과 “봄빛 미니 꽃다발”이 표시된다.
- D2 는 키워드별로 불러온다. 로딩, 빈 결과, 실패(다시 검색)를 따로 표시하고 한 키워드의 실패가 다른 카드와 본문을 지우지 않는다.
- D3 의 하단 버튼은 장소면 좌표로 카카오맵을, 선물이면 상품 페이지를 연다(`url_launcher`). 열 수 없으면 링크를 복사한다. 지도 SDK 키가 없어 화면 안 지도는 장소 표시로 대신한다.
- 서버 응답은 charset 없는 `application/json` 이라 본문을 UTF-8 바이트로 직접 디코딩한다.

### 시험

```powershell
# backend (DB 시험은 alembic upgrade head 한 PostgreSQL 에서 RUN_DB_TESTS=1)
python -m pytest tests/test_discovery.py tests/test_discovery_db.py
# frontend
dart run test/discovery/discovery_client_test.dart
flutter test test/discovery
```

## 3. 남은 일과 다른 담당에게 넘길 것

| 내용 | 담당 | 이유 |
|---|---|---|
| `rooms.match_id` → `matches.id` FK | C | C 의 DB 시험이 matches 행 없이 임의 match_id 로 방을 만든다. FK 를 걸려면 시험에서 매칭을 먼저 만들어야 한다. |
| D1 → C4 대화방 이동 | C | C4 화면이 생기면 `MatchTab(onRoomOpened:)` 연결 |
| 매칭 생성(초대 코드)과 해제 | D (C-05 합의 후) | 6주 추정 밖. 합의되면 API·화면·시험을 산정한다. |
| 실제 공급자 키로 검증, 화면 안 지도 | D (키 발급 후) | 카카오·네이버 키, 지도 SDK 키 필요 |
