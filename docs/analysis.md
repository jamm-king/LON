# B 상세 기획 · 업로드, 파싱, 판독, 검색

[설계 목차](README.md) · [기능 요구사항](functional-requirements.md) · [API 계약](contracts.md) · [테이블 명세](table-specification.md) · [WBS](wbs.md)

B 담당 범위의 구현 기준이다. **제안** 표시는 팀 검토가 필요한 결정 초안이다. 합의되면 기능 요구사항과 계약 문서에 옮긴다.

## 1. 1주차 결정 사항 제안

| 질문 | 제안 | 이유 |
|---|---|---|
| 지원 파일 형식 **제안** | 카카오톡 내보내기 텍스트(PC · Android · iOS · Mac CSV), PNG · JPEG · WebP 캡처. 파일 하나에 10MB 이하 | 내보내기 형식 네 가지를 모두 읽어야 사용자가 기기를 가리지 않는다. 그 외 형식은 415로 거절한다. |
| 그룹 대화 **제안** | 1:1 대화만. 화자가 3명 이상이면 failed, `GROUP_CHAT_UNSUPPORTED` | ERD의 판독 하나 = 원본 하나 · 유형 하나와 다툼 비율 두 칸에 맞춘다. |
| 호감도 척도 **제안** | 0~100 정수. 통계 점수와 AI 점수의 평균 | [화면 시안 B3](design/screens/B3-like.png)이 0~100점 막대다. 기능 요구사항 B-05의 “통계와 AI 해석 결합”을 평균으로 나타낸다. |
| 통계 항목 **제안** | 화자별 메시지 수, 글자 수, 질문 수, 웃음 표현 수, 먼저 말 건 횟수, 평균 답장 시간(초) | 텍스트 · 캡처 양쪽에서 같은 이름으로 계산된다. 캡처에는 보낸 시각이 없어 답장 시간은 비운다. |
| 최소 대화량 **제안** | 두 사람 메시지 합계 4개 이상 | 이보다 적으면 점수를 만들지 않는다(P-04). |

## 2. 파일과 역할

| 파일 | 내용 |
|---|---|
| `backend/app/analysis/router.py` | POST · GET · DELETE `/v1/analyses`, 오류 본문 `{"code","trace_id"}`, 요청 로그 |
| `service.py` | 형식 확인 → 원본 저장 → queued 작업 생성, 조회 · 삭제 규칙 |
| `worker.py` | 작업 선점(lease) → 판독 → 결과 확정, 삭제 정리. `python -m app.analysis.worker` 로 따로 실행 가능 |
| `pipeline.py` | 대화 한 건을 요약 · 결과 · 검색 구간으로 바꾸는 순수 계산 |
| `kakao.py` · `capture.py` | 텍스트 파싱, 캡처 판독(OCR) |
| `masking.py` · `stats.py` | 이름 · 번호 가리기, 화자별 통계와 통계 점수 |
| `ai.py` | 규칙 모델(기본) · Gemini 모델, 임베딩 |
| `storage.py` | 로컬 폴더(기본) · S3 원본 저장소 |
| `repository.py` · `models.py` | 테이블 4개와 상태 전이. 마이그레이션은 `0003_analysis` |
| `public.py` | 다른 모듈이 부르는 함수 (4절) |
| `samples/` | W1B 합성 자료 (6절) |
| `frontend/lib/features/analysis/` | B1 자료 선택, B2 진행 · 실패, B3 결과 · 삭제 확인 |

공용 파일 변경은 `backend/requirements.txt` 4줄(python-multipart, pgvector, boto3, google-genai)과 `backend/migrations/env.py` import 1줄뿐이다. 설정은 공용 `config.py` 대신 `analysis/settings.py`에서 읽는다.

## 3. 처리 흐름

1. 앱이 `POST /v1/analyses`로 파일 하나와 kind를 보낸다. 서버는 내용으로 형식을 판별하고 원본을 저장한 뒤 `202 {"id","status":"queued"}`를 돌려준다. 판독은 응답 뒤 백그라운드에서 시작한다(NF-03).
2. 작업자가 대기 행을 `FOR UPDATE SKIP LOCKED`로 선점하고 attempts를 늘린다. 선점 기한(기본 120초)이 지나면 다른 작업자가 다시 가져간다.
3. 파싱 · 캡처 판독 → 이름표 붙이기와 가리기 → 통계 → AI 해석 → 검색 구간 임베딩 순서로 처리한다.
4. 결과 확정은 `status = processing`, 같은 lease_token, 유효한 기한을 조건으로 상태와 요약 · 구간 · 결과를 한 트랜잭션에 쓴다. 조건이 맞지 않으면 전체를 버린다. 삭제 중이거나 기한이 지난 작업은 결과를 되살리지 않는다(T10).
5. AI · 저장소 일시 장애는 queued로 돌려 재시도한다. 세 번째 시도까지 실패하면 failed로 끝낸다.
6. 삭제는 즉시 deleting으로 바꿔 조회 · 요약 · 검색을 막고 202를 돌려준다. 정리 단계에서 A의 정리 함수 → 원본 삭제 → 부모 행 삭제(자식은 CASCADE) 순서로 진행한다. 중간에 실패하면 deleting 행을 남겨 다음 정리 때 다시 시도한다.

### 실패 code

| code | 상태 | 뜻 | 앱 안내 |
|---|---|---|---|
| UNSUPPORTED_FILE | 415 접수 거절 | 카톡 내보내기 · 캡처가 아니다 | 다른 파일 선택 |
| EMPTY_FILE · FILE_TOO_LARGE | 422 접수 거절 | 빈 파일 · 10MB 초과 | 다른 파일 선택 |
| STORAGE_UNAVAILABLE | 503 접수 거절 | 원본 저장 실패 | 잠시 뒤 다시 |
| INSUFFICIENT_DATA | failed | 메시지 4개 미만 또는 한 사람 말뿐 | 점수 없음, 더 긴 대화 선택 |
| UNREADABLE_CAPTURE | failed | 캡처에서 화자 · 글자를 읽지 못함 | 선명한 캡처나 대화 파일 선택 |
| GROUP_CHAT_UNSUPPORTED | failed | 3명 이상 대화 | 1:1 대화 선택 |
| AI_UNAVAILABLE · PROCESSING_FAILED · PROCESSING_TIMEOUT | failed | 재시도를 모두 쓴 일시 장애 | 잠시 뒤 다시 |

## 4. 다른 담당과의 연결

| 받는 쪽 | 함수 · 데이터 | 동작 |
|---|---|---|
| A (W2A · W4A) | `from app.analysis.public import get_summary` → `get_summary(actor_id, analysis_id)` | `KatalkSummarySchema(analysis_id, summary)`. 미완료 · 실패는 `AnalysisNotReady`(409), 없거나 남의 것 · 삭제 중은 `AnalysisNotFound`(404). 예외에 `status_code`, `code`가 있다. |
| A | `search_conversation(actor_id, analysis_id, query, limit=3)` | 원문 구간 검색(B-04). 같은 소유자 · ready 상태 · 같은 임베딩 모델의 구간만 찾는다. |
| A (W5A) | 정리 함수 자리 `CounselDetacher(owner_id, analysis_id)` | 삭제 정리 때 B가 먼저 부른다. `worker.default_worker`가 A의 `detach_counsel`을 호출해 상담을 무효화하고 Redis 기록과 판독 참조를 정리한다. |
| C (W5C) | `judge(actor_id, messages)` | messages는 `sender_id`, `text`를 가진 객체나 dict. 등장 순서대로 첫 번째 · 두 번째 화자로 판결문과 비율을 글로 돌려준다. 한쪽 말뿐이면 판단 보류 문장, AI 장애는 `AiUnavailable`(code `AI_UNAVAILABLE`). 결과는 저장하지 않는다. |
| D | 결과의 `hints` | B3 화면이 `RecommendationCards(hints: ...)`에 그대로 넘긴다. 원문은 보내지 않는다. |

### 앱에서 상담 연결

`COUNSEL_API_URL`을 지정하면 실제 파일 선택과 서버 판독을 사용한다. B3에서 **이 내용으로 상담하기**를 누르면 판독에 사용한 로그인과 판독 ID를 A1으로 전달한다. A는 세션 생성과 매 턴 재생 전에 B의 `get_summary`로 접근 가능 여부를 검증한다. [시연 방법](../README.md#w4a-판독-연결-및-중단-복구)

## 5. 호감도 점수식과 개인정보

- 통계 점수 = 100 × (0.30 균형 + 0.25 먼저 말 걸기 + 0.20 질문 + 0.10 웃음 + 0.15 답장 속도). 균형은 상대 메시지 수 ÷ 내 메시지 수(최대 1), 답장 속도는 10분 이하 1 → 6시간 0, 시각을 모르면 0.5다.
- 최종 점수 = (통계 점수 + AI 점수) ÷ 2, 반올림. 두 값은 `stats.stat_score`, `stats.ai_score`로 남긴다.
- “상대”는 내보내기 머리말의 `OOO 님과 카카오톡 대화`에서 정한다. 머리말이 없으면 처음 말한 사람을 상대로 본다. 캡처는 오른쪽 말풍선이 나다.
- AI · DB에 넘기기 전에 이름을 이름표(상대 · 나, 또는 첫 번째 · 두 번째 화자)로 바꾸고 전화번호 · 이메일 · 계좌번호 · 긴 숫자를 가린다. 통계와 검색 구간에도 실명이 없다.
- 로그에는 trace_id, analysis_id, 결과 code, 처리 시간만 남긴다. 파일 이름 · 대화 · 토큰은 남기지 않는다(NF-07).

## 6. W1B 합성 자료와 기대 요약

`backend/app/analysis/samples/`에 같은 4개 발화를 네 가지로 둔다: `promise_pc.txt`, `promise_android.txt`, `promise_ios.txt`, `promise_capture.png`. 다툼 예시는 `dispute_pc.txt`다.

| 순서 | 화자 | 발화 |
|---|---|---|
| 1 | 상대 | 이번 주 토요일에 성수에서 볼래? |
| 2 | 나 | 좋아! 몇 시쯤? |
| 3 | 상대 | 오후 2시에 성수역 3번 출구 어때? |
| 4 | 나 | 응 그때 봐 ㅎㅎ |

A에게 넘기는 기대 요약(규칙 모델 기준, 네 형식 모두 같음):

```text
상대와 나의 1:1 대화(메시지 4개). 주요 발화: 상대 "이번 주 토요일에 성수에서 볼래?", 상대 "오후 2시에 성수역 3번 출구 어때?".
```

규칙 모델 결과: 텍스트 호감도 75점(통계 90 · AI 60), 캡처 71점(보낸 시각이 없어 답장 속도 0.5), 다툼 예시 57 : 43. 앱의 합성 응답(`analysis_client.dart`)도 같은 값을 쓴다.

## 7. 실행과 설정

| 환경변수 | 기본값 | 뜻 |
|---|---|---|
| ANALYSIS_AI_PROVIDER | rule | `gemini`면 판독 · 캡처 OCR에 Gemini를 쓴다. 기본 규칙 모델은 외부 호출이 없다. |
| GEMINI_API_KEY | 없음 | Gemini 키. 실제 값은 각자 `.env`에만 둔다. |
| ANALYSIS_GEMINI_MODEL | gemini-3.5-flash-lite | 판독 모델 |
| ANALYSIS_EMBEDDER | hash | `gemini`면 Gemini 임베딩. 기본은 글자 해시 256차원 |
| ANALYSIS_S3_BUCKET | 없음 | 있으면 비공개 S3(SSE AES256), 없으면 로컬 임시 폴더 |
| ANALYSIS_STORAGE_DIR | 시스템 임시 폴더/lon-analysis | 로컬 원본 위치 |
| ANALYSIS_MAX_UPLOAD_BYTES | 10485760 | 파일 크기 상한 |
| ANALYSIS_LEASE_SECONDS · ANALYSIS_MAX_ATTEMPTS | 120 · 3 | 선점 기한, 최대 시도 |
| ANALYSIS_CPU_MODE | process | 파싱 · 통계 · 임베딩을 돌릴 곳. `process`는 별도 프로세스, `thread`는 같은 프로세스의 스레드 |
| ANALYSIS_CPU_SLOTS | 1 | 서버 프로세스 하나에서 동시에 돌리는 파싱 · 임베딩 수 |
| ANALYSIS_JOB_SLOTS | 2 | API 프로세스 하나가 동시에 진행하는 판독 수. 나머지는 차례가 올 때까지 `queued`로 기다린다 |

- 파싱 · 통계 · 임베딩은 API 이벤트 루프 밖(`cpu.py`의 프로세스 풀)에서 돈다. 같은 루프에서 돌리면 1MB 판독 한 건에 약 2.3초 동안 접수와 조회가 멈췄다([NF-03 기록](analysis-verification.md#nf-03)).
- 접수할 때는 파일 앞 500줄만 읽어 카톡 형식인지 본다. 전체 파싱은 작업자가 한다.
- 판독은 요청과 떼어 낸 작업으로 돌고, 차례가 온 뒤에 선점한다. 검색 구간은 500개씩 나눠 저장한다(한 INSERT의 값 32,767개 제한).
- API 서버만 띄워도 업로드 직후 백그라운드에서 판독한다. 서버가 중간에 멈춘 작업과 삭제 정리는 작업자 `docker compose exec api python -m app.analysis.worker`가 이어서 처리한다. compose에 작업자 서비스를 따로 둘지는 C와 정한다.
- Gemini 무료 등급은 입력이 학습에 쓰일 수 있다. 실제 사용자 대화로 켜기 전에 C의 AI 전달 동의(1주차 결정)와 맞춘다.

## 8. 시험

| 시험 | 위치 |
|---|---|
| T02 텍스트 3형식과 캡처의 화자 순서 · 발화 수 · 약속 문장 검색 | `tests/test_analysis_pipeline.py` |
| T03 점수 · 비율 합 100 · 빈 자료 점수 없음 | `tests/test_analysis_api.py`, `test_analysis_worker.py`, `frontend/test/analysis/analysis_client_test.dart` |
| T09 다른 계정 조회 · 삭제 · 검색 거부 | `tests/test_analysis_api.py`, `test_analysis_worker.py` |
| T10 · NF-09 처리 중 삭제 후 결과 미복원, 삭제 뒤 요약 · 검색 거부 | `tests/test_analysis_worker.py`, `test_analysis_db.py` |
| T10 삭제한 판독으로 상담 재연결 거부 (A `read_summary`) | `tests/test_analysis_worker.py` |
| NF-03 1MB 텍스트 접수 1초 이하 | `tests/test_analysis_worker.py`, 측정 `scripts/bench_analysis_nf03.py` |
| T11 · NF-11 글자 150% 화면 흐름 | `frontend/test/analysis/analysis_large_text_test.dart` |
| NF-07 로그에 대화 · 토큰 · 파일 이름 없음 | `tests/test_analysis_api.py`, `test_analysis_worker.py` |
| PostgreSQL 제약 · 동시 선점 · 기한 만료 · 구간 7천 개 저장, T10 상담 세션 무효(PostgreSQL + Redis) | `tests/test_analysis_db.py` (`RUN_DB_TESTS=1`) |

실행 결과와 측정값은 [B 검수 기록](analysis-verification.md)에 있다. Gemini · S3는 가짜 클라이언트로만 시험했다. 실제 공급자 연동 결과는 따로 기록한다.

## 9. 세부 정의 제안 · B-07 재회, B-08 바람기

[기능 요구사항 6장](functional-requirements.md)의 질문에 대한 B의 **제안**이다. 구현하지 않았다. 합의되면 기능 요구사항 · 계약 · 테이블 명세에 옮기고 작업 ID를 새로 받는다.

### B-07 재회 가능성

| 질문 | 제안 | 이유 |
|---|---|---|
| 대화 외에 필요한 정보 **제안** | 헤어진 날짜(필수), 헤어진 뒤 연락 여부(없음 · 가끔 · 자주), 헤어진 이유 한 가지 선택(연락 문제 · 다툼 · 거리 · 기타) | 같은 대화라도 헤어진 시점 앞뒤를 나눠야 변화를 볼 수 있다. 이유는 자유 입력 대신 선택지로 받아 개인정보를 줄인다. |
| 입력 자료 **제안** | 지금의 카톡 업로드를 그대로 쓴다(텍스트 · 캡처 1개, `kind=reunion`). 헤어진 날짜 앞뒤 각각 메시지 4개 이상 | 파싱 · 가리기 · 통계 · 검색 구간을 다시 만들지 않는다. 한쪽 구간만 있으면 `INSUFFICIENT_DATA`. |
| 근거 **제안** | 헤어진 뒤 상대가 먼저 말 건 횟수, 상대 답장 시간 변화, 상대의 질문 수 변화, 사과 · 고마움 표현 유무, 다툼 주제가 다시 나오는지 | 지금 통계 항목(먼저 말 걸기 · 답장 시간 · 질문 수)을 헤어지기 전과 뒤로 나눠 비교한다. 새 계산은 사과 · 고마움 단어 목록 하나뿐이다. |
| 척도 **제안** | 점수 대신 세 단계(낮음 · 알 수 없음 · 열려 있음)와 근거 목록 | 재회는 맞혔는지 확인할 정답 자료가 없다. 백분율로 보이면 확률처럼 읽힌다. 호감도처럼 단서와 함께 “AI 추정”을 표시한다. |
| 안내 문구 **제안** | “대화에 보이는 변화만 정리했어요. 상대의 마음이나 앞일을 알려 주지 않아요.” | P-06(AI 추정 표시)과 같은 방식 |

### B-08 바람기 테스트

| 질문 | 제안 | 이유 |
|---|---|---|
| 설문과 대화 분석 중 무엇을 쓰나 **제안** | **설문만**. 사용자가 자기 관계에 대해 답하는 12문항(최근 3개월, 4단계 응답) | 대화만 보고 특정 상대에게 “바람기”를 매기면 사실이 아닐 때 피해가 크다. 상대가 동의하지 않은 대화를 이 목적으로 분석하지 않는다. |
| 결과 **제안** | “관계 불안 점검” 세 단계(안정 · 살펴볼 점 있음 · 대화가 필요함)와 응답이 높았던 항목 2~3개. 상대에 대한 판정 문장은 만들지 않는다 | 결과를 상대가 아닌 사용자의 불안과 관계 상태로 돌린다. 같은 응답이면 항상 같은 결과가 나와 설명할 수 있다. |
| 문항 예 **제안** | 약속 변경이 잦아졌다, 휴대폰을 숨기는 일이 늘었다, 연락 시간이 불규칙해졌다, 내가 의심해서 확인한 적이 있다 | 행동 변화와 사용자 자신의 불안을 함께 묻는다. |
| 해석 한계 안내 **제안** | “이 결과는 상대가 바람을 피우는지 알려 주지 않아요. 걱정되는 점은 상대와 직접 이야기해 보세요.” 결과 화면 맨 위에 둔다 | 기능 요구사항 B-08의 “해석 한계 안내” |
| 저장 **제안** | 응답과 결과를 저장하지 않고 화면에서만 보여 준다. 저장이 필요하면 삭제 흐름(UC-05)과 같은 규칙을 따른다 | 민감한 관계 정보다. 저장하지 않으면 새 테이블과 삭제 시험이 필요 없다. |

### 팀에 물을 것

1. B-07에서 `kind=reunion`을 analyses에 추가해도 되는가 (CHECK 제약과 B3 화면 분기가 바뀐다)
2. B-08을 B 화면에 둘지, 판독 탭 밖의 별도 진입점으로 둘지
3. A 상담이 B-07 결과를 맥락으로 쓸지 (쓴다면 `get_summary`에 단계와 근거를 넣는다)
