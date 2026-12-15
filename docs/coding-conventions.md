# 코딩 컨벤션과 협업 규칙

[설계 목차](README.md) · [API 계약](contracts.md) · [DB 명세](table-specification.md) · [WBS](wbs.md)

기존 Flutter와 FastAPI 코드에 맞춘 팀 제안이다. 예시는 새 기능을 추가할 때 적용한다. 도구 설정과 자동 검사는 별도 구현 대상이다.

## 1. 코드 위치와 의존성

| 담당 | Flutter 기능 폴더 | FastAPI 패키지 | 공개 경계 |
|---|---|---|---|
| A | features/counsel | app/counsel | 세션, 턴, advise |
| B | features/analysis | app/analysis | 판독, get_summary, judge |
| C | features/messenger, features/auth | app/messenger, 기존 app/auth.py | 인증, 방, 메시지 |
| D | features/discovery | app/discovery | get_chat_pair, 추천 API와 공용 카드 |

- Flutter 경로는 frontend/lib, 서버 경로는 backend 기준이다. 탭 등록은 main.dart, 라우터 등록은 app/main.py에서 관리한다. C가 공통 변경을 조율한다.
- 서버에서는 HTTP·소켓 처리, 입출력 검증, 업무 규칙, 저장소 접근을 각각 router.py, schemas.py, service.py, repository.py로 나눈다. 작은 기능은 필요한 파일부터 만든다. 모델은 모듈별 models.py에 두고 기존 User를 재선언하지 않는다.
- 다른 모듈의 테이블을 직접 수정하지 않는다. 예를 들어 A는 B의 get_summary를 사용하고 C는 D의 get_chat_pair를 호출한다. A/B 화면은 D가 제공하는 카드에 hints만 전달한다.

## 2. 이름과 형식

| 대상 | 규칙 | 예 |
|---|---|---|
| Python 모듈·함수·변수 | snake_case | get_summary, analysis_id |
| Python 클래스·스키마 | PascalCase | KatalkSummarySchema, AnalysisOut |
| Dart 파일 | snake_case.dart | analysis_screen.dart |
| Dart 타입과 위젯 | PascalCase | AnalysisScreen |
| Dart 메서드·필드 | lowerCamelCase | loadReport, clientMessageId |
| JSON·DB 열 | snake_case | client_message_id |
| DB 테이블 | 복수형 snake_case | analysis_reports |
| 설정 환경변수 | 대문자와 밑줄 | JWT_SECRET |

Python은 공백 4칸과 타입 힌트, Dart는 dart format 결과를 사용한다. JSON 이름은 DTO 변환 단계에서만 바꾼다. 예를 들어 앱의 clientMessageId는 전송 시 client_message_id다. 기존 API의 사용자 ID는 정수이고 신규 UUID는 JSON 문자열이다.

## 3. Flutter

- 화면은 표시와 입력을 맡고 API 호출과 응답 변환은 별도 클라이언트에서 처리한다. 전역 상태 관리 패키지는 아직 정하지 않았다.
- 비동기 작업 후 화면이 유효한지 확인한다. dispose에서 구독, 타이머, 컨트롤러를 정리한다. 탭 전환만으로 같은 소켓과 스트림을 중복 생성하지 않는다.
- 로딩, 빈 결과, 오류, 재시도를 구분한다. 채팅은 roomId와 seq, 상담은 sessionId와 turnId로 응답을 식별한다. 세션 변경 후 늦게 도착한 응답을 새 화면에 붙이지 않는다.
- 인증 토큰은 플랫폼 보안 저장소를 사용하도록 설계한다. 로그아웃 시 보안 저장소와 개인 화면 상태를 지운다. 서버 비밀 키는 앱에 포함하지 않는다.

## 4. FastAPI와 데이터 변경

- 기존 get_current_user 의존성으로 호출자를 식별한다. 요청 본문에 포함된 사용자 ID로 권한을 결정하지 않는다. 소켓도 연결과 메시지 처리 시 권한을 확인한다.
- 외부 요청과 응답은 Pydantic으로 검증한다. 신규 오류에는 code와 trace_id를 담고, 기존 인증의 detail 형식을 유지한다. SSE 전송 시작 후 실패는 error 이벤트, 소켓 실패는 error 프레임으로 처리한다.
- 비동기 경로에서 동기 네트워크 호출로 이벤트 루프를 막지 않는다. 외부 호출은 기한을 두고, AI 응답을 기다리는 동안 DB 행 잠금을 유지하지 않는다.
- 업무 단위의 트랜잭션은 서비스가 관리한다. 중복 요청 처리는 DB 제약과 함께 검증한다. 메시지는 커밋 후 전파한다. 작업자마다 별도 AsyncSession을 사용한다.
- 스키마 변경 시 모델과 마이그레이션, [ERD](erd.md), 테이블 명세를 같이 갱신한다. Alembic 도입 전에는 기준 스키마를 먼저 정한다. create_all은 기존 열을 변경하지 못한다.
- 로그에는 trace_id, 모듈, 결과 코드, 처리 시간을 기록한다. 토큰·비밀번호·대화·원본·서명 URL을 기록하지 않는다. .env.example에는 실제 키를 넣지 않는다.

## 5. 브랜치와 리뷰

작업 하나를 한 PR로 추적한다. 브랜치 예시는 `codex/w3c-room-history`, 커밋 예시는 `feat(messenger): 방별 메시지 이력 조회 추가`다. 변경 성격에 따라 feat, fix, test, docs, refactor, chore를 사용한다.

공개 계약 변경은 소비자와 먼저 예시를 맞춘다. 필수 필드를 바꿀 때는 이전 형식을 읽는 기간과 제거 조건을 정한다. 마이그레이션이 겹치면 병합 전에 부모 리비전을 확인한다.

### PR 본문 예시

```markdown
## 변경 범위
W3C · UC-07 · C4 · INT-04
같은 매칭으로 대화를 다시 시작할 때 기존 방을 반환한다.

## 검증
- [ ] T06 동시 개설 요청 두 건의 방 ID가 같다.
- [ ] 대화 불허 시 새 방이 생성되지 않는다.
- [ ] 변경한 계약과 DB 명세를 D가 확인했다.

## 배포 영향
rooms.match_id 유일 제약 추가 전 기존 중복 여부를 확인한다.
미실행 시험과 복구 방법을 적는다.
```

## 6. 로컬 검사

해당 프로젝트 루트에서 실행한다. 플랫폼별 빌드 준비는 [저장소 README](../README.md)를 참고한다.

```powershell
# frontend
dart format --output=none --set-exit-if-changed lib
flutter analyze
# 테스트를 추가한 뒤
flutter test
```

```powershell
# backend
python -m compileall -q app
# pytest와 테스트 환경을 구성한 뒤
python -m pytest
```

compileall은 문법 검사만 수행한다. Alembic은 [서버 의존성](../backend/requirements.txt)에, pytest는 [개발 의존성](../backend/requirements-dev.txt)에 포함되어 있으며, DB 테스트는 `RUN_DB_TESTS=1` 환경변수로 실행한다. 서버 시험은 backend/tests, Flutter 시험은 frontend/test 아래에 기능별로 배치한다. 외부 서비스 응답은 합성 자료로 대체하고 실제 공급자 연동 결과는 따로 기록한다.
