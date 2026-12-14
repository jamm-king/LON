# 아키텍처와 클래스 다이어그램

[설계 목차](README.md) · [계약](contracts.md) · [ERD](erd.md) · [테이블 명세서](table-specification.md)

하나의 FastAPI 앱에서 모듈별 라우터를 등록한다. 내부 호출은 공개 함수로 연결하고 각 모듈은 자신이 관리하는 데이터만 변경한다. 별도 분석 작업자는 긴 판독 요청이 API 응답을 막지 않도록 두는 제안이다.

```mermaid
flowchart TB
    App[Flutter 앱] -->|REST · SSE · WebSocket| API[FastAPI 인증 및 라우팅]
    API --> A[A 상담]
    API --> B[B 판독]
    API --> C[C 메신저]
    API --> D[D 매칭과 추천]
    C -->|선택한 메시지| A
    C -->|선택한 메시지| B
    C -->|매칭 검증| D
    A -->|요약 조회| B
    A -->|상담 세션 정보| PG
    B --> S3[(S3 원본)]
    B --> PG[(PostgreSQL · pgvector)]
    W[B 분석 작업자] -->|작업 선점과 결과 저장| PG
    W --> S3
    W --> AI[LLM · Vision · 임베딩]
    A --> AI
    A --> R[(Redis)]
    C --> R
    C --> PG
    D --> PG
    D --> Ext[지도 · 커머스 검색]
```

A/B가 추천 키워드를 반환하면 Flutter가 D의 API를 호출한다. 추천 장애가 상담 완료나 판독 저장을 막지 않는다. Redis는 상담 체크포인트와 실시간 알림을 맡고 채팅 이력은 PostgreSQL에서 복원한다.

## 클래스 관계

핵심 도메인의 논리 모델이다. User 이외에는 제안이며 각 클래스가 반드시 테이블 하나에 대응하지는 않는다.

```mermaid
classDiagram
    class User {
        int id
        string email
        string nickname
    }
    class CounselSession {
        string id
        int ownerId
        string personaId
        string analysisId
        ask()
    }
    class Analysis {
        string id
        int ownerId
        string status
        string objectKey
        complete()
        delete()
    }
    class KatalkSummarySchema {
        string analysisId
        string summary
    }
    class Chunk {
        int ordinal
        string text
        vector embedding
    }
    class Report {
        string kind
        string explanation
    }
    class Match {
        string id
        int userA
        int userB
        bool canChat
    }
    class Room {
        string id
        string matchId
        open()
    }
    class Message {
        string roomId
        int seq
        int senderId
        string clientMessageId
        string text
    }
    class RecommendationService {
        search(kind, keyword)
    }
    class Card {
        string kind
        string title
        string url
    }
    User "1" --> "0..*" CounselSession : owns
    User "1" --> "0..*" Analysis : owns
    Analysis "1" *-- "0..1" KatalkSummarySchema
    Analysis "1" *-- "0..*" Chunk
    Analysis "1" *-- "0..1" Report
    CounselSession "0..*" --> "0..1" Analysis : references
    User "2" -- "0..*" Match : participates
    Match "1" -- "0..1" Room
    Room "1" *-- "0..*" Message
    User "1" --> "0..*" Message : sends
    RecommendationService ..> Card : returns
```

| 담당 | 저장 및 무결성 규칙 |
|---|---|
| A | Redis 키에 사용자와 세션 ID를 함께 사용한다. 다른 세션의 기록을 섞지 않는다. 연결한 분석이 삭제되면 해당 요약을 포함한 체크포인트를 다시 쓰지 않는다. |
| B | 분석 하나에 원본 하나와 판독 유형 하나를 연결한다. 검색 전에 소유자·분석 ID·삭제 여부를 제한한다. 작업자는 대기 행을 원자적으로 선점하고 작업 기한이 지난 행은 다시 처리한다. 결과 기록 시 현재 작업 토큰과 상태를 확인한다. |
| C | 방의 참여자는 매칭의 서로 다른 두 사용자다. match_id는 방에서 유일하다. 메시지는 (room_id, seq)와 (room_id, sender_id, client_message_id)에 각각 유일 제약을 둔다. 방별 순번은 같은 트랜잭션에서 할당한다. |
| D | 매칭 참여자와 대화 가능 여부를 관리한다. C는 D의 공개 함수로 확인한다. 추천 카드는 응답 객체로 취급한다. 결제·배송 모델은 선물 방식 확정 후 추가한다. |
