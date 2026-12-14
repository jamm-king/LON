# 상태 다이어그램

[설계 목차](README.md) · [이벤트 계약](contracts.md)

## 판독 작업 · B-01~06, P-03~04

```mermaid
stateDiagram-v2
    [*] --> queued : 원본 저장과 접수 성공
    queued --> processing : 작업 선점
    processing --> queued : 작업 기한 초과
    processing --> ready : 요약과 결과 저장
    processing --> failed : 판독 불가 또는 재시도 소진
    queued --> deleting : 삭제 요청
    processing --> deleting : 삭제 요청
    ready --> deleting : 삭제 요청
    failed --> deleting : 삭제 요청
    deleting --> deleting : 저장소 정리 재시도
    deleting --> [*] : 정리 완료
```

접수 전 거절된 파일은 작업을 만들지 않는다. failed에서 사용자가 다시 업로드하면 새 ID를 부여한다. deleting부터 조회를 막고 늦게 끝난 작업이 결과를 되살리지 않게 한다.

## 상담 한 턴 · A-01~04, INT-01

```mermaid
stateDiagram-v2
    [*] --> Checking
    Checking --> Clarifying : 상황 정보 부족
    Checking --> Advising : 맥락 확보
    Clarifying --> Streaming : 추가 질문 생성
    Advising --> Streaming : 조언 생성
    Streaming --> Complete : done 수신
    Streaming --> Interrupted : 오류 또는 단절
    Interrupted --> Checking : 미완료 턴 재시도
    Interrupted --> Complete : 서버 확정 결과 재생
    Complete --> [*]
```

추가 질문도 한 턴으로 확정한다. 사용자가 답하면 같은 세션에 새 turn_id를 발급한다. 재생 시 부분 답변을 확정본으로 교체한다.

## 채팅 연결 · C-01, NF-08

```mermaid
stateDiagram-v2
    [*] --> Connecting
    Connecting --> Syncing : 인증 및 참여 확인
    Syncing --> Online : 이력 병합 완료
    Online --> Syncing : 순번 공백 또는 정기 확인
    Online --> Offline : 단절
    Syncing --> Offline : 단절
    Offline --> Connecting : 재접속
    Connecting --> Closed : 인증 또는 권한 거부
    Online --> Closed : 로그아웃 또는 권한 상실
    Syncing --> Closed : 권한 상실
    Closed --> [*]
```

소켓을 먼저 연결한 뒤 이력 조회 중 받은 메시지를 버퍼에 쌓는다. 조회가 끝나면 방별 순번으로 병합한다. 권한이 없으면 자동 재연결을 중단한다.

## 추천 카드 · C-03~04, INT-02

```mermaid
stateDiagram-v2
    [*] --> Hidden
    Hidden --> Loading : 키워드 있음
    Loading --> Visible : 후보 있음
    Loading --> Empty : 결과 없음
    Loading --> Failed : 오류 또는 시간 초과
    Failed --> Loading : 다시 검색
    Visible --> [*] : 화면 종료
    Empty --> [*] : 화면 종료
    Hidden --> [*] : 키워드 없음
```

카드별 상태를 관리한다. 한 키워드의 실패가 다른 카드나 본문을 지우지 않는다.
