# API와 이벤트 계약 초안

[설계 목차](README.md) · [상태](states.md) · [호출 순서](sequences.md)

기존 서버는 POST /auth/signup, POST /auth/login, GET /auth/me, GET /health를 제공한다. 아래 신규 경로는 /v1 기준이다. Flutter에서 로그인으로 받은 Bearer 토큰을 HTTP 및 WebSocket 연결 헤더에 전달한다. 사용자 ID는 서버가 토큰으로 결정한다.

## HTTP

| 담당 | 메서드와 경로 | 요청 | 성공 |
|---|---|---|---|
| B | POST /analyses | multipart file, kind는 interest 또는 dispute | 202 반환값은 id, status |
| B | GET /analyses/{id} | 소유자만 조회 | 200 처리 상태, 완료 시 report와 hints, 실패 시 code |
| B | DELETE /analyses/{id} | 소유자만 삭제 | 202 즉시 조회 차단 후 저장소 정리 |
| A | POST /sessions | persona_id와 선택 항목 analysis_id | 201 반환값은 id |
| A | POST /sessions/{id}/turns | text, turn_id | 200 text/event-stream |
| D | POST /recommendations | kind, keyword | 200 cards 배열, 결과가 없으면 빈 배열 |
| D | GET /matches | 현재 사용자 | 200 items 배열에 id, 상대 nickname, can_chat |
| C | POST /rooms | match_id | 201 신규 또는 200 기존 방의 id |
| C | GET /rooms/{id}/messages?after=0 | 마지막 연속 수신 seq, 기본 0 | 200 items 오름차순 최대 50개와 has_more |
| C | GET /rooms/{id}/ws | WebSocket 업그레이드 | 101 참여자만 연결 |

신규 HTTP 오류 본문은 `{"code":"ANALYSIS_NOT_READY","trace_id":"t1"}` 형식이다. 인증 실패 401, 허용되지 않은 매칭 403, 없거나 타인 소유인 자료 404, 상태 충돌 409, 미지원 파일 415, 잘못된 입력 422, 외부 서비스 일시 장애 503으로 구분한다. 기존 인증 API의 detail 형식은 유지한다.

## B → A 및 앱 판독 결과

B의 내부 함수 `get_summary(actor_id, analysis_id)`는 소유권과 완료 여부를 확인한 후 아래 첫 객체를 반환한다. 미완료는 409, 삭제된 자료는 404다. 두 번째 객체는 앱 조회 예시다.

```json
{"analysis_id":"b1","summary":"두 사람이 주말 만남을 조율하고 있다."}
```

```json
{"id":"b1","status":"ready","report":{"kind":"dispute","explanation":"약속 시간을 서로 다르게 이해했다.","shares":[45,55],"clues":[{"title":"첫 번째 화자","detail":"시간을 다시 확인하지 않았어요.","speaker":0}],"stats":{"message_count":6}},"hints":[{"kind":"gift","keyword":"화해 꽃다발"}]}
```

shares는 두 화자의 등장 순서이며 합계는 100이다. interest는 shares 대신 score를 쓴다. 척도 확정 전에는 예시 수치를 실제 결과로 해석하지 않는다. 근거 부족 시 status는 failed, code는 INSUFFICIENT_DATA로 두고 점수는 생략한다. clues와 stats는 B3 화면용 선택 필드다. 실패 code와 검색 함수 `search_conversation`은 [판독 상세](analysis.md)에 있다.

## A → Flutter → D

SSE 이벤트마다 빈 줄을 붙인다. delta는 수신 순서로 이어 붙이고 done에서 확정한다. 연결이 끊기거나 error가 오면 부분 답변을 미완료로 표시한다. 같은 turn_id의 완료 요청은 저장한 결과를 재생하고 진행 중 중복 요청은 409로 처리한다.

```text
event: delta
data: {"turn_id":"a1","text":"주말에 함께 갈 곳을 정해 보세요."}

event: done
data: {"turn_id":"a1","hints":[{"kind":"place","keyword":"성수동 디저트"}]}

```

A/B의 hints 각 항목을 D에 그대로 전달한다. 원문 대화는 보내지 않는다. D의 place 카드는 지도 좌표를 포함하며 gift는 좌표를 생략한다. 카드의 subtitle, description, image_url은 화면용 선택 필드다. [D 상세](discovery.md)

```json
{"cards":[{"kind":"place","title":"예시 카페","lat":37.54,"lng":127.05,"url":"https://example.org/place/1"}]}
```

## D ↔ C 및 채팅방 AI

D의 `get_chat_pair(actor_id, match_id)`는 참여자이며 can_chat이 참일 때만 두 사용자 ID를 반환한다. C는 방 생성·재접속·전송 시 권한을 확인한다. 아래 JSON은 소켓 프레임별 예시다.

```json
[
  {"type":"send","client_message_id":"m1","text":"토요일 어때?"},
  {"type":"message","room_id":"r1","seq":1,"sender_id":7,"client_message_id":"m1","text":"토요일 어때?"},
  {"type":"ai.request","request_id":"q1","mode":"counsel","seqs":[1],"confirmed":true},
  {"type":"ai.result","request_id":"q1","room_id":"r1","text":"시간을 함께 제안해 보세요."}
]
```

- message는 발신자에게 저장 확인 역할도 한다. 중복 send에는 기존 message를 발신자에게만 돌려준다. 저장 후 Redis로 방에 배포한다. 순번 공백, 재접속, 주기적 동기화 시 HTTP 이력으로 보충하고 방과 seq로 중복을 제거한다.
- C는 확인된 요청에 한해 현재 방의 지정 메시지만 읽는다. counsel은 A의 `advise(actor_id, messages)`, dispute는 B의 `judge(actor_id, messages)`로 전달한다. 두 함수는 표시용 텍스트를 반환한다. 원본 파일 업로드와 별개 경로다.
- 제안 기본값은 요청자에게만 결과를 전달하는 방식이다. 공개 채널에 게시하지 않는다. 오류는 `{"type":"error","request_id":"q1","code":"AI_UNAVAILABLE"}`로 응답한다. 만료된 연결은 4401, 권한이 사라진 연결은 4403으로 닫는다.

## 메신저 상담 함수 W4A

C는 사용자 확인과 방 참여 권한 검사를 마친 뒤 현재 방에서 선택한 메시지만 순서대로 읽는다. 취소한 요청에는 함수를 호출하지 않는다. 메시지는 `sender_id`와 `text`를 가진 객체 또는 딕셔너리다. `room_id`가 있으면 모든 항목의 방이 같아야 한다.

```python
from app.counsel.public import advise
from app.counsel.store import CounselError

try:
    text = await advise(actor_id=7, messages=[
        {"room_id": room_id, "sender_id": 8, "text": "토요일에 만날까?"},
    ])
except CounselError as exc:
    # 빈 목록, 잘못된 메시지, 여러 방이 섞인 경우 422 INVALID_INPUT
    await send_private_error(request_id, exc.code)
else:
    await send_private_result(request_id, text)
```

위 전송 함수는 C의 요청자 전용 응답 처리를 나타낸다. `advise`는 표시용 문자열을 반환하며 상담 세션과 채팅 이력을 변경하지 않는다. WebSocket 요청 라우팅과 개인 응답 전달은 W5C 범위다.
