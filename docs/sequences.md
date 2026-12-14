# 시퀀스 다이어그램

[설계 목차](README.md) · [API 계약](contracts.md) · [상태 전이](states.md)

## 1. 파일 접수부터 판독까지

```mermaid
sequenceDiagram
    participant F as Flutter
    participant B as B 판독 API
    participant S as S3
    participant DB as PostgreSQL
    participant W as B 작업자
    F->>B: POST /analyses
    alt 형식 오류
        B-->>F: 415 또는 422
    else 입력 유효
        B->>S: 비공개 원본 저장
        B->>DB: queued 작업 생성
        B-->>F: 202 id
        W->>DB: 작업 선점
        W->>S: 원본 읽기
        alt 텍스트
            W->>W: 정규식 파싱
        else 캡처
            W->>W: Vision으로 화자와 문장 추출
        end
        W->>W: 통계 및 구조화 결과 검증
        W->>DB: 성공 시 요약과 벡터 및 결과 저장 또는 failed 기록
        F->>B: GET /analyses/{id}
        B->>DB: 소유자와 상태 조회
        B-->>F: 상태 및 결과
    end
```

## 2. 분석을 연결한 상담과 추천 · INT-01, INT-02

```mermaid
sequenceDiagram
    participant F as Flutter
    participant A as A 상담
    participant B as B 판독
    participant R as Redis
    participant D as D 추천
    F->>A: POST /sessions with analysis_id
    A->>B: get_summary
    alt 미완료 또는 접근 불가
        B-->>A: 409 또는 404
        A-->>F: 연결 실패 안내
    else 사용 가능
        B-->>A: KatalkSummarySchema
        A->>R: 사용자별 세션 초기화
        A-->>F: 201 id
        F->>A: POST /sessions/{id}/turns
        A->>R: 맥락 조회
        loop 답변 생성
            A-->>F: SSE delta
        end
        A->>R: 확정한 턴 저장
        A-->>F: SSE done 과 hints
        opt 추천 키워드 존재
            F->>D: POST /recommendations
            alt 검색 성공
                D-->>F: cards
            else 검색 실패
                D-->>F: 503
                F->>F: 본문 유지 및 재시도 표시
            end
        end
    end
```

판독 결과에서 바로 추천을 열 때도 같은 hints 계약을 사용한다.

## 3. 매칭에서 방 개설 및 메시지 전송 · INT-04, C-01

```mermaid
sequenceDiagram
    participant F as 발신 앱
    participant C as C 메신저
    participant D as D 매칭
    participant DB as PostgreSQL
    participant R as Redis
    participant G as 수신 앱
    F->>C: POST /rooms with match_id
    C->>D: get_chat_pair
    alt 대화 불허
        D-->>C: 거절
        C-->>F: 403 또는 404
    else 대화 허용
        D-->>C: 두 참여자 ID
        C->>DB: 기존 방 조회 또는 생성
        C-->>F: room_id
        F->>C: WebSocket 연결
        G->>C: WebSocket 연결
        C->>C: 각각의 참여 권한 확인
        F->>C: send
        C->>DB: 중복 검사 및 저장 확정
        C-->>F: message 저장 확인
        opt 새 메시지
            C->>R: 방 채널에 발행
            R-->>C: 수신 연결 담당 노드에 전달
            C-->>G: message
        end
    end
```

발행이 누락되어도 저장된 이력은 남는다. 수신 앱이 마지막 연속 순번 다음부터 다시 조회한다.

## 4. 채팅방 AI 호출 · INT-03

```mermaid
sequenceDiagram
    actor U as 요청자
    participant F as Flutter
    participant C as C 메신저
    participant A as A 상담
    participant B as B 판독
    F-->>U: 전달할 메시지와 공개 대상 표시
    alt 취소
        U->>F: 취소
        F->>F: 선택 해제
    else 확인
        U->>F: 확인
        F->>C: ai.request
        C->>C: 참여 권한 및 선택한 순번 확인
        alt 다른 방 또는 잘못된 범위
            C-->>F: error
        else 상담
            C->>A: advise
            A-->>C: 조언
            C-->>F: ai.result
        else 다툼 판독
            C->>B: judge
            B-->>C: 판독문
            C-->>F: ai.result
        end
    end
```

AI 호출 실패 시 요청자에게만 error를 반환한다. 일반 메시지 전송은 계속 가능해야 한다.
