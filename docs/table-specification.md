# PostgreSQL 테이블 명세서

[설계 목차](README.md) · [ERD](erd.md) · [API 계약](contracts.md) · [검수 계획](verification.md)

## 표기와 적용 범위

- users는 현재 SQLAlchemy 선언 기준이다. 나머지는 개발 전 설계안이다. 실제 운영 DB의 스키마를 조회한 결과는 아니다.
- PK는 기본 키, FK는 외래 키, UK는 단일 열 유일 키다. 한 표에 PK가 여러 개라면 함께 하나의 기본 키를 이룬다. 추가 복합 제약은 표 아래에 적었다.
- NULL 허용 여부를 열별로 표기한다. 기본값의 ‘앱’은 서버가 UUID를 생성한다는 뜻이다. ‘자동’은 기존 정수 PK 자동 증가, ‘-’는 기본값 없음이다. 계약의 b1, r1 등은 UUID를 줄여 쓴 예시다.
- 신규 시간 열은 timestamptz를 사용하고 API에서는 UTC로 직렬화한다. updated_at은 변경 시 서비스에서 다시 설정한다. PK와 UK의 인덱스는 중복 생성하지 않는다.
- 별도 표시가 없는 FK는 부모 삭제를 제한한다. 판독의 요약·구간·결과만 부모 행 삭제 시 ON DELETE CASCADE로 정리한다. 기존 users의 탈퇴·보존 정책은 별도 결정한다.

| 테이블 | 소유자 | 용도 | 관련 요구사항 |
|---|---|---|---|
| [users](#users) | C | 회원 계정 | COM-01~03 |
| [analyses](#analyses) | B | 판독 작업과 원본 | B-01~06, P-03 |
| [analysis_summaries](#analysis_summaries) | B | 상담용 요약 | B-04, INT-01 |
| [analysis_chunks](#analysis_chunks) | B | 검색용 대화 구간 | B-02~04 |
| [analysis_reports](#analysis_reports) | B | 판독 결과 | B-05~06, INT-02 |
| [counsel_sessions](#counsel_sessions) | A | 상담 세션 메타데이터 | A-01~04, INT-01 |
| [matches](#matches) | D | 두 사용자 간 매칭 | C-05, INT-04 |
| [rooms](#rooms) | C | 1대1 채팅방 | C-01, INT-04 |
| [messages](#messages) | C | 확정 채팅 메시지 | C-01, NF-08 |

## users

C 담당 · 회원 계정 · COM-01~03

| 열 | PostgreSQL 형식 | 키 | NULL 허용 | 기본값 | 의미 |
|---|---|---|---|---|---|
| id | integer | PK | 아니요 | 자동 | 사용자 번호 |
| email | varchar(255) | UK | 아니요 | - | 로그인 이메일 |
| password_hash | varchar(255) | - | 아니요 | - | bcrypt 해시 |
| nickname | varchar(50) | - | 아니요 | - | 표시 이름 |
| created_at | timestamp | - | 아니요 | now() | 가입 시각 |

현재 [User 모델](../backend/app/models.py) 기준이다. email에 유일 인덱스가 있다. 소문자 변환은 인증 API가 수행하며 닉네임 중복은 허용한다. created_at은 시간대가 없는 기존 열이다.

## analyses

B 담당 · 판독 작업과 원본 · B-01~06, P-03

| 열 | PostgreSQL 형식 | 키 | NULL 허용 | 기본값 | 의미 |
|---|---|---|---|---|---|
| id | uuid | PK | 아니요 | 앱 | 작업 ID |
| owner_id | integer | FK | 아니요 | - | users.id |
| kind | text | - | 아니요 | - | interest 또는 dispute |
| object_key | text | UK | 아니요 | - | 비공개 S3 객체 키 |
| source_type | text | - | 아니요 | - | txt 또는 image |
| status | text | - | 아니요 | queued | 처리 단계 |
| attempts | integer | - | 아니요 | 0 | 작업 선점 횟수 |
| lease_token | uuid | - | 예 | - | 현재 실행을 식별하는 토큰 |
| lease_until | timestamptz | - | 예 | - | 선점 만료 시각 |
| error_code | text | - | 예 | - | 실패 시 API code |
| trace_id | text | - | 아니요 | - | 최초 요청 추적 ID |
| created_at | timestamptz | - | 아니요 | now() | 접수 시각 |
| updated_at | timestamptz | - | 아니요 | now() | 상태 변경 시각 |

- CHECK로 kind, source_type, status의 허용값과 attempts ≥ 0을 제한한다. status는 [판독 상태도](states.md)의 queued, processing, ready, failed, deleting 중 하나다. processing에서만 두 lease 열이 모두 필수이며 그 외에는 둘 다 NULL이다. failed에서만 error_code를 채운다.
- 복합 UNIQUE (id, owner_id)는 상담 소유자 검증에 사용한다. 인덱스는 (owner_id, created_at DESC), queued 전용 (created_at, id), processing 전용 (lease_until)이다.
- 선점할 때 attempts를 증가시킨다. 완료 시 processing과 동일 토큰 및 유효 기한을 조건으로 결과와 상태를 한 트랜잭션에서 기록한다. 상태 갱신에 실패하면 해당 결과 전체를 롤백한다.

## analysis_summaries

B 담당 · 상담용 요약 · B-04, INT-01

| 열 | PostgreSQL 형식 | 키 | NULL 허용 | 기본값 | 의미 |
|---|---|---|---|---|---|
| analysis_id | uuid | PK,FK | 아니요 | - | analyses.id |
| summary | text | - | 아니요 | - | 상담에 전달할 요약문 |
| created_at | timestamptz | - | 아니요 | now() | 작성 시각 |

빈 요약문을 거부한다. PK로 한 작업에 요약 한 건만 허용한다. get_summary는 부모의 owner_id와 ready 상태를 확인하고 analysis_id와 summary만 반환한다.

## analysis_chunks

B 담당 · 검색용 대화 구간 · B-02~04

| 열 | PostgreSQL 형식 | 키 | NULL 허용 | 기본값 | 의미 |
|---|---|---|---|---|---|
| analysis_id | uuid | PK,FK | 아니요 | - | analyses.id |
| ordinal | integer | PK | 아니요 | - | 0부터 시작하는 구간 순서 |
| content | text | - | 아니요 | - | 화자와 발화 순서를 보존한 구간 |
| embedding | vector | - | 아니요 | - | 검색용 임베딩 |
| model_key | text | - | 아니요 | - | 임베딩 모델과 버전 |

복합 PK (analysis_id, ordinal), CHECK (ordinal >= 0). 부모 소유자와 ready 상태를 검사한 뒤 같은 분석과 모델의 후보만 검색한다. 초기에는 PK 범위 내 정확 검색을 사용한다. 모델 확정 후 차원 수를 고정하고 검색 부하를 측정해 벡터 인덱스를 결정한다.

## analysis_reports

B 담당 · 판독 결과 · B-05~06, INT-02

| 열 | PostgreSQL 형식 | 키 | NULL 허용 | 기본값 | 의미 |
|---|---|---|---|---|---|
| analysis_id | uuid | PK,FK | 아니요 | - | analyses.id |
| explanation | text | - | 아니요 | - | 판독 근거 또는 판결문 |
| score | numeric | - | 예 | - | 호감도 점수 |
| first_share | smallint | - | 예 | - | 첫 화자의 과실 비율 |
| second_share | smallint | - | 예 | - | 두 번째 화자의 과실 비율 |
| stats | jsonb | - | 아니요 | {} | 화자별 발화 수 등 집계 |
| hints | jsonb | - | 아니요 | [] | 추천 키워드 배열 |
| clues | jsonb | - | 아니요 | [] | B3 근거 목록 (title, detail, 다툼은 speaker 0·1). [판독 상세](analysis.md) |
| created_at | timestamptz | - | 아니요 | now() | 결과 확정 시각 |

- CHECK로 점수만 있거나 두 비율만 있는 경우를 허용한다. 각 비율은 0~100의 정수이며 합은 100이다. NULL 검사를 명시한다. stats는 객체, hints는 배열이다.
- B가 저장 전에 부모 kind와 결과 유형을 대조한다. interest는 score, dispute는 첫 등장 순서로 두 값을 묶은 shares를 반환한다. 점수 척도는 미정이다. ready 전환 시 요약과 결과가 각각 한 건인지 확인한다. 실패한 작업에는 확정 결과를 남기지 않는다.

## counsel_sessions

A 담당 · 상담 세션 메타데이터 · A-01~04, INT-01

| 열 | PostgreSQL 형식 | 키 | NULL 허용 | 기본값 | 의미 |
|---|---|---|---|---|---|
| id | uuid | PK | 아니요 | 앱 | 세션 ID |
| owner_id | integer | FK | 아니요 | - | users.id |
| persona_id | text | - | 아니요 | - | 설정에 등록한 상담사 식별자 |
| analysis_id | uuid | FK | 예 | - | 선택한 판독 작업 |
| created_at | timestamptz | - | 아니요 | now() | 상담 시작 시각 |
| invalidated_at | timestamptz | - | 예 | - | 요약 삭제 등으로 사용 중단된 시각 |

- 복합 FK (analysis_id, owner_id) → analyses(id, owner_id). 기본 MATCH SIMPLE로 분석 없는 상담도 허용한다. 인덱스는 (owner_id, created_at DESC)와 (analysis_id)다.
- A는 세션 생성 시 페르소나와 판독 소유권·상태를 검증한다. 이후에도 사용 중단된 세션의 턴 생성과 재생을 거부한다. 세션 행에는 대화 원문을 복제하지 않는다.

## matches

D 담당 · 두 사용자 간 매칭 · C-05, INT-04

| 열 | PostgreSQL 형식 | 키 | NULL 허용 | 기본값 | 의미 |
|---|---|---|---|---|---|
| id | uuid | PK | 아니요 | 앱 | 매칭 ID |
| user_a | integer | FK | 아니요 | - | users.id 중 작은 값 |
| user_b | integer | FK | 아니요 | - | users.id 중 큰 값 |
| can_chat | boolean | - | 아니요 | false | 대화 허용 여부 |
| created_at | timestamptz | - | 아니요 | now() | 매칭 생성 시각 |
| updated_at | timestamptz | - | 아니요 | now() | 권한 변경 시각 |

CHECK (user_a < user_b)로 자기 매칭을 방지한다. 두 ID는 생성 후 바꾸지 않는다. 사용자별 목록용 (user_a, created_at DESC), (user_b, created_at DESC) 인덱스를 둔다. 재매칭 정책이 미정이라 사용자 쌍에 영구 유일 제약을 걸지 않는다. 대화 허용 여부는 D에서 결정한다.

## rooms

C 담당 · 1대1 채팅방 · C-01, INT-04

| 열 | PostgreSQL 형식 | 키 | NULL 허용 | 기본값 | 의미 |
|---|---|---|---|---|---|
| id | uuid | PK | 아니요 | 앱 | 방 ID |
| match_id | uuid | FK,UK | 아니요 | - | matches.id |
| last_seq | bigint | - | 아니요 | 0 | 마지막 확정 메시지 순번 |
| created_at | timestamptz | - | 아니요 | now() | 개설 시각 |

CHECK (last_seq >= 0). match_id의 유일 제약으로 동시 방 개설을 처리한다. 충돌 시 권한 확인 후 기존 방을 반환한다. 참여자는 matches에서 읽는다.

## messages

C 담당 · 확정 채팅 메시지 · C-01, NF-08

| 열 | PostgreSQL 형식 | 키 | NULL 허용 | 기본값 | 의미 |
|---|---|---|---|---|---|
| room_id | uuid | PK,FK | 아니요 | - | rooms.id |
| seq | bigint | PK | 아니요 | - | 1부터 시작하는 방별 순번 |
| sender_id | integer | FK | 아니요 | - | users.id |
| client_message_id | text | - | 아니요 | - | 앱이 생성한 재전송 식별자 |
| text | text | - | 아니요 | - | 메시지 본문 |
| created_at | timestamptz | - | 아니요 | now() | 저장 시각 |

- 복합 PK (room_id, seq), UNIQUE (room_id, sender_id, client_message_id), CHECK (seq > 0). 빈 본문과 빈 전송 ID를 거부한다. PK로 after 이후 이력을 조회한다. sender_id에 별도 인덱스를 둔다.
- C는 매칭 권한을 확인하고 방 행을 잠근 뒤 중복 여부를 검사한다. 같은 ID와 본문이면 기존 결과를 반환하고 본문이 다르면 충돌로 처리한다. 신규 전송만 last_seq 증가와 메시지 삽입을 함께 커밋하고 이후 배포한다. sender_id FK 자체는 방 참여 여부를 보장하지 않는다.

## 삭제와 재접속 시 지킬 규칙

1. B는 삭제 요청이 승인되면 상태를 deleting으로 바꾸고 선점 정보를 비운다. 이후 조회와 검색, 작업 결과 확정은 모두 차단한다. A는 연결된 분석 상태를 확인해 새 요청과 기존 응답 재생을 막는다.
2. A의 정리 함수가 연결된 세션을 무효화하고 Redis 체크포인트와 턴 캐시를 제거한다. 정리가 성공하면 analysis_id만 NULL로 바꾼다. owner_id는 유지한다. 중간에 실패하면 무효 상태를 유지하며 다시 처리한다.
3. B는 S3 원본 삭제와 세션 분리를 확인한 뒤 부모 작업을 삭제한다. 정리에 실패하면 deleting 행을 남겨 재시도한다. 이미 삭제된 객체도 정리 성공으로 처리한다.
4. 상담 재접속 시 Redis 데이터가 만료되었으면 세션 만료를 안내한다. 같은 turn_id의 재생 보장은 캐시 보존 기간에 한정한다. 보존 기간은 미정이다.

## 마이그레이션과 검증 순서

1. C가 기존 users 정의와 vector 확장을 확인한다. B의 analyses와 D의 matches는 독립적으로 만들 수 있다.
2. analyses 이후 B의 세 자식 테이블과 A의 counsel_sessions를 추가한다. matches 이후 C가 rooms, messages 순서로 추가한다.
3. 빈 DB와 기존 계정이 있는 시험 DB에서 각각 적용한다. 기존 로그인 성공, 타인 분석 연결 거부, 비율 합계 오류 거부, 자기 매칭 거부, 중복 방·메시지 거부를 확인한다.
4. [통합 시험 T04~T10](verification.md)에서 DB 제약만으로 검증할 수 없는 권한, 지연 작업, Redis와 S3 정리까지 확인한다.
