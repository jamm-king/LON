# B 검수 기록 · 판독

[B 상세](analysis.md) · [검수 계획](verification.md) · [품질 목표](non-functional-requirements.md)

[검수 계획](verification.md)의 B 주관 시험(T02 · T03 · T10)과 B 몫(T09 · T11 · NF-03)을 실행한 결과다. 합성 자료만 썼다.

## 환경

| 항목 | 값 |
|---|---|
| 빌드 | main `7bed798` 위의 가지 `dev/b-verify` |
| 장치 | Windows 11, Intel 64 (논리 코어 5), Python 3.11.18, Flutter 3.50.2 |
| DB · Redis | WSL Ubuntu 24.04의 PostgreSQL 16.16 + pgvector, Redis. 마이그레이션 `0006_messenger_match_fk`까지 적용 |
| 모델 | 규칙 모델(RuleBasedModel), 해시 임베딩. 외부 AI · S3 호출 없음 |

## 결과

| 시험 | 기대값 | 실제값 | 통과 | 재현 |
|---|---|---|---|---|
| T02 | 같은 4개 발화를 PC · Android · iOS 텍스트와 캡처로 넣으면 화자 순서 · 발화 수가 같고, “몇 시에 어디서 만나기로 했어?”로 약속 문장이 검색된다 | 네 형식 모두 발화 4개, 순서 같음. 검색 1위가 약속 문장. PostgreSQL 검색에서도 같음. 시험 10개 통과 | 통과 | `pytest tests/test_analysis_pipeline.py tests/test_analysis_parsing.py -k "t02 or three_export or same_summary or capture or promise"` |
| T03 | 고정 모델 점수와 화면이 같다. 비율 합이 100이 아니면 확정하지 않는다. 빈 자료 · 실패에는 점수가 없다 | 호감도 75점(캡처 71점), 다툼 비율 합 100. 합이 100이 아닌 AI 응답은 거절하고, DB CHECK도 거절. 실패는 code만 있고 점수 없음. 서버 18개 · 앱 29개 시험 통과 | 통과 | `pytest tests/test_analysis_api.py tests/test_analysis_worker.py tests/test_analysis_ai.py -k "t03 or p04 or bad_sum or normalize_shares or unreadable or interest_score or clamped or fixes_sum"`, `dart run test/analysis/analysis_client_test.dart` |
| T09 (B 몫) | 계정 9가 계정 7의 판독을 조회 · 삭제 · 검색하면 거부된다. 로그에 대화 · 토큰 · 파일 이름이 없고 요청마다 추적 ID가 있다 | 조회 · 삭제 404, 검색 결과 0건(PostgreSQL 포함). 로그에 trace_id · code · 처리 시간만 있음. 시험 9개 통과 | 통과 | `pytest tests/test_analysis_api.py tests/test_analysis_worker.py -k "t09 or only_for_owner or other_owner or require_login or nf07 or trace or no_conversation"` |
| T10 (B+A) | 처리 중 삭제한 뒤 작업이 끝나도 자료가 다시 보이지 않는다. 완료된 판독도 삭제 후 요약 · 검색 · 상담 재연결이 거부된다 | 처리 중 삭제 → 결과 확정 거부. 완료 후 삭제 → 요약 · 검색 404. PostgreSQL + Redis에서 A의 상담 세션을 연결한 뒤 삭제 · 정리하면 세션이 무효가 되고(`invalidated_at`), 판독 연결이 끊기고, Redis 대화 상태가 지워지고, 같은 판독으로 상담을 다시 열면 404 `ANALYSIS_NOT_FOUND` | 통과 | `pytest tests/test_analysis_worker.py -k "t10 or expired_lease or detacher or cleanup"`, `RUN_DB_TESTS=1 pytest tests/test_analysis_db.py` |
| DB 제약 · 동시성 | 두 작업자가 같은 작업을 잡지 못한다. 기한이 지난 선점은 결과를 확정하지 못한다. 잘못된 결과는 DB가 거절한다 | `test_analysis_db.py` 11개 통과 (동시 선점 1개만 성공, 기한 만료 확정 거부, CHECK 4종, 검색 구간 7,018개 저장) | 통과 | `RUN_DB_TESTS=1 pytest tests/test_analysis_db.py` |
| T11 (B 몫) | 글자 150%에서 판독 화면의 주요 버튼이 잘리지 않고 접근성 이름이 있다 | 360×640 · 412×915 화면, 글자 100% · 150%에서 B1 → B2 → B3(호감도 · 다툼), 삭제 확인 창, 실패 화면까지 넘김. 넘침 오류 0건, 버튼 이름 검사 통과. 시험 16개 통과 | 통과 (위젯 시험) | `flutter test test/analysis/analysis_large_text_test.dart` |
| NF-03 | 1MB 텍스트 접수 응답 p95 1초 이하. 판독을 5초 늦춰도 접수와 상태 조회가 된다 | PostgreSQL: 접수 p95 602ms, 상태 조회 p95 297ms, 실패 0건 (아래 표) | 통과 | `python -m scripts.bench_analysis_nf03 --db` |

## NF-03

[품질 목표](non-functional-requirements.md)의 조건대로 쟀다. 동시 사용자 10명이 한꺼번에 한 번씩 보내 예열한 뒤, 1MB(1,000,138바이트) 텍스트를 10번씩, 모두 100번 올렸다. 판독 모델은 응답 전에 5초를 기다린다. 서버는 측정 도구와 다른 프로세스에서 uvicorn으로 띄웠다. 설정은 기본값(`ANALYSIS_JOB_SLOTS=2`, `ANALYSIS_CPU_SLOTS=1`)이다.

| 항목 | PostgreSQL | 메모리 저장소 |
|---|---|---|
| 접수 응답 (POST, 100번) | p50 388ms · **p95 602ms** · 최대 630ms | p50 293ms · **p95 338ms** · 최대 344ms |
| 판독 중 상태 조회 (GET, 100번) | p50 122ms · **p95 297ms** · 최대 502ms | p50 58ms · **p95 317ms** · 최대 667ms |
| 조회 때 상태 | 100번 모두 `queued` (차례 대기) | 100번 모두 `queued` |
| 판독 완료까지 (접수부터, 100건) | p50 310초 · p95 537초 · 최대 556초 | p50 243초 · p95 415초 · 최대 429초 |
| 실패 · 시간 초과 | 0건 | 0건 |

시험하면서 버그 다섯 개를 찾아 고쳤다.

| 문제 | 영향 | 고친 것 |
|---|---|---|
| 파싱 · 통계 · 임베딩이 API 이벤트 루프 안에서 돌았다 | 1MB 한 건에 약 2.3초 동안 다른 요청이 멈춤. 접수가 30초를 넘겨 끊김 | 별도 프로세스 풀에서 계산 (`app/analysis/cpu.py`) |
| 접수할 때 1MB 파일 전체를 파싱해 형식을 확인했다 | 접수 한 건에 약 0.17초 | 앞 500줄만 보고 판단 |
| 판독을 `BackgroundTasks`로 돌렸다 | 판독이 끝날 때까지 같은 연결의 다음 요청(상태 조회)이 기다림. 30초 넘는 조회 발생 | 요청과 떼어 낸 작업으로 실행 (`router.run_detached`) |
| 검색 구간을 INSERT 문 하나에 모두 넣었다 | 메시지가 약 1만 3천 개를 넘으면 값 32,767개 제한에 걸려 판독이 끝나지 않음 (1MB = 구간 7,018개 × 5칸) | 500개씩 나눠 저장 (`repository.CHUNK_BATCH`) |
| 선점(기한 120초)한 뒤에 계산 차례를 기다렸다 | 한꺼번에 많이 들어오면 차례를 기다리다 기한이 끝나 결과를 저장하지 못함. 105건 중 25건만 완료 | 차례가 온 뒤에 선점. 기다리는 작업은 `queued`로 남는다 (`router._in_turn`, `ANALYSIS_JOB_SLOTS`) |

- 위 네 번째 · 다섯 번째 문제는 메모리 저장소에서는 드러나지 않았다. 메모리 저장소는 INSERT 제한이 없고 시계가 멈춰 있다. PostgreSQL로 재야 하는 이유다.
- 고치는 중간 단계 값: 계산을 스레드로만 옮겼을 때 접수 p95 5.7초(파이썬은 한 프로세스에서 한 번에 한 스레드만 계산한다). 선점 순서를 고치기 전 PostgreSQL 접수 p95 4.0초 · 조회 p95 2.4초.
- 측정용 메모리 저장소는 검색 구간 벡터의 개수만 남긴다. 100건의 벡터를 파이썬 리스트로 들고 있으면 측정 PC가 메모리를 디스크로 옮기며 멈췄다.
- 이 PC에서는 DB 주소를 `localhost`로 쓰면 연결 하나에 2.2초가 걸렸다(IPv6를 먼저 시도). `127.0.0.1`은 0.17초라 측정은 `127.0.0.1`로 했다. compose의 `db` 호스트와는 관계없다.
- 판독 완료 시간은 `ANALYSIS_JOB_SLOTS`(동시 진행 판독 수)와 `ANALYSIS_CPU_SLOTS`(동시 계산 수)에 달려 있다. 1MB 대화 100개를 한꺼번에 넣는 것은 실제 사용보다 훨씬 무거운 조건이다.

## 남은 것

| 항목 | 이유 | 하는 법 |
|---|---|---|
| T11 실제 Android · iOS 기기 | 기기 · 에뮬레이터가 없다 | 각 플랫폼 글자 크기 150%에서 같은 흐름 |
| 실제 Gemini · S3로 판독 | 비용 · 키가 필요하다. 가짜 클라이언트로만 시험했다 | `ANALYSIS_AI_PROVIDER=gemini`, `ANALYSIS_S3_BUCKET` 설정 후 같은 시험 |
