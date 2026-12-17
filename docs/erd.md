# 럽올낫 데이터베이스 ERD

[설계 목차](README.md) · [테이블 명세서](table-specification.md) · [클래스 다이어그램](architecture.md)

PostgreSQL 16과 pgvector 기준의 목표 구조다. 현재 모델은 users 하나이며 나머지 8개는 신규 제안이다. 두 그림의 users는 같은 테이블이다. 선은 외래 키 관계를 나타내며 왼쪽 부모 한 건에 연결할 수 있는 자식 수를 오른쪽 끝에 표시했다.

## 판독과 상담 · B → A

```mermaid
erDiagram
    users ||..o{ analyses : owns
    users ||..o{ counsel_sessions : starts
    analyses |o..o{ counsel_sessions : provides_context
    analyses ||--o| analysis_summaries : summarizes
    analyses ||--o{ analysis_chunks : contains
    analyses ||--o| analysis_reports : produces
    users {
        integer id PK
        varchar(255) email UK
        varchar(255) password_hash
        varchar(50) nickname
        timestamp created_at
    }
    analyses {
        uuid id PK
        integer owner_id FK
        text kind
        text object_key UK
        text source_type
        text status
        integer attempts
        uuid lease_token
        timestamptz lease_until
        text error_code
        text trace_id
        timestamptz created_at
        timestamptz updated_at
    }
    counsel_sessions {
        uuid id PK
        integer owner_id FK
        text persona_id
        uuid analysis_id FK
        timestamptz created_at
        timestamptz invalidated_at
    }
    analysis_summaries {
        uuid analysis_id PK, FK
        text summary
        timestamptz created_at
    }
    analysis_chunks {
        uuid analysis_id PK, FK
        integer ordinal PK
        text content
        vector embedding
        text model_key
    }
    analysis_reports {
        uuid analysis_id PK, FK
        text explanation
        numeric score
        smallint first_share
        smallint second_share
        jsonb stats
        jsonb hints
        jsonb clues
        timestamptz created_at
    }
```

- 판독 없이 상담을 시작할 수 있다. 같은 사용자가 한 판독을 여러 상담에 연결할 수 있다. 세션의 analysis_id와 owner_id가 함께 판독을 참조한다.
- 접수 직후에는 요약과 결과가 없다. ready 상태에서는 각각 한 건이 필요하다. 검색 구간은 분석별 순서로 식별한다.
- 기획의 판독 작업 하나는 원본 하나와 판독 유형 하나를 대상으로 한다. 그룹 채팅 및 여러 파일을 합친 판독은 입력 정책 확정 후 검토한다.

## 매칭과 채팅 · D → C

```mermaid
erDiagram
    users ||..o{ matches : user_a
    users ||..o{ matches : user_b
    matches ||..o| rooms : opens
    rooms ||--o{ messages : contains
    users ||..o{ messages : sends
    users {
        integer id PK
        varchar(255) email UK
        varchar(255) password_hash
        varchar(50) nickname
        timestamp created_at
    }
    matches {
        uuid id PK
        integer user_a FK
        integer user_b FK
        boolean can_chat
        timestamptz created_at
        timestamptz updated_at
    }
    rooms {
        uuid id PK
        uuid match_id FK, UK
        bigint last_seq
        timestamptz created_at
    }
    messages {
        uuid room_id PK, FK
        bigint seq PK
        integer sender_id FK
        text client_message_id
        text text
        timestamptz created_at
    }
```

- matches의 두 외래 키는 서로 다른 사용자를 가리킨다. 대화 허용 전에는 방이 없어도 된다. 허용 후 같은 매칭으로 두 번 요청해도 방은 하나다.
- 메시지 순번은 방 안에서 유일하다. 같은 발신자가 보낸 요청의 재시도는 별도 복합 유일 키로 식별한다.
- 방에서 요청한 개인용 AI 결과는 일반 메시지 이력에 기록하지 않는다.

## 저장소 경계

| 저장소 | 담당 | 저장 대상과 조회 기준 |
|---|---|---|
| PostgreSQL | 전원 | 계정, 판독 작업과 결과, 상담 연결 정보, 매칭, 방, 확정 메시지 |
| S3 | B | 비공개 원본 파일. analyses.object_key로만 연결하고 만료되는 다운로드 주소는 저장하지 않는다. |
| Redis | A | 사용자 ID와 세션 ID로 LangGraph 상태를 구분한다. turn_id별 진행 여부와 확정 답변·hints를 보관한다. |
| Redis Pub/Sub | C | 방별 실시간 전달에 사용한다. 재접속 시 이력은 messages에서 복구한다. |
| 외부 검색 | D | 추천 카드는 요청 시 구성한다. 추천 이력 저장은 미정이다. |

페르소나는 초기에는 설정으로 관리한다. 사주·게임·시뮬레이션 이력, 프로필과 선물 이미지 연결, 결제·배송, 재회·바람기 테스트 결과는 상세 기획 이후 정한다. [기능 요구사항 6절](functional-requirements.md)을 참고한다.
