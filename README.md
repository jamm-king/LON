# LON (Luv Or Not)

Flutter + FastAPI + PostgreSQL(pgvector) + Redis

[4인 개발 설계 및 요구사항 문서](docs/README.md)

```
LON/
├── docker-compose.yml   # db(pgvector) / redis / api
├── backend/             # FastAPI
│   ├── alembic.ini      # Alembic 설정
│   ├── migrations/      # DB 마이그레이션 (0001_baseline 등)
│   ├── scripts/         # 테스트 계정 시드 스크립트
│   ├── tests/           # pytest 공용 픽스처 및 테스트
│   └── app/
│       ├── main.py      # 앱 생성, 라우터 등록, /health
│       ├── auth.py      # 회원가입 / 로그인(JWT) / 내 정보
│       ├── models.py    # User 테이블
│       ├── db.py        # DB 세션, Redis 클라이언트
│       ├── config.py    # 환경변수
│       └── {counsel,analysis,messenger,discovery}/router.py  # 담당자별 /v1 라우터
└── frontend/            # Flutter (탭: 상담 / 판독 / 메신저)
    └── lib/features/{counsel,analysis,messenger}/
```

## 백엔드 실행

```bash
cp .env.example .env        # JWT_SECRET 값 바꾸기
docker compose up --build
```

- Swagger: http://localhost:8000/docs
- 상태 확인: http://localhost:8000/health → `{"db":"ok","redis":"ok"}`
- 코드 수정 시 자동 재시작 (`--reload`). `requirements.txt` 를 바꾸면 `docker compose up --build` 다시 실행.
- DB 초기화: `docker compose down -v`

### DB 마이그레이션 (Alembic)

- `docker compose up` 실행 시 서버 시작 전에 `alembic upgrade head` 가 자동 실행됩니다.
- 모델 변경 후 마이그레이션 생성:
  1. 새 모듈의 모델 파일을 `backend/migrations/env.py` 에 import 합니다.
  2. `docker compose exec api alembic revision --autogenerate -m "add rooms"` 실행 후 생성된 파일을 검토합니다.
- PR 병합 전 `alembic heads` 로 헤드가 하나인지 확인합니다. 2개 이상이면 `down_revision` 을 이어서 맞춥니다.
- 기존 `create_all` 로 만든 로컬 DB도 별도 작업 없이 그대로 업그레이드됩니다.

### 테스트

```bash
python -m venv .venv
pip install -r backend/requirements-dev.txt
cd backend
python -m pytest
```

- DB가 필요한 테스트는 Docker DB 실행 후 `RUN_DB_TESTS=1 python -m pytest` 로 실행합니다.
- `backend/tests/conftest.py` 의 `client`, `users`, `login_as` 픽스처를 다른 모듈 테스트에서도 그대로 사용할 수 있습니다.

### 테스트 계정

```bash
docker compose exec api python -m scripts.seed_test_users
```

- 생성되는 계정: `tester7@example.com` / `lon-test-7`, `tester8@example.com` / `lon-test-8`, `tester9@example.com` / `lon-test-9` (ID 7·8·9).

### 모듈 라우터

- 각 담당자는 자기 모듈의 `backend/app/<module>/router.py` 에만 경로를 추가합니다(공통 prefix `/v1`).

### 인증 API

| 메서드 | 경로 | 바디 | 응답 |
| --- | --- | --- | --- |
| POST | `/auth/signup` | `{"email","password"(8자+),"nickname"}` | 201 유저 정보 |
| POST | `/auth/login` | `{"email","password"}` | `{"access_token","token_type"}` |
| GET | `/auth/me` | 헤더 `Authorization: Bearer <토큰>` | 유저 정보 |

다른 모듈 라우터에서 로그인 유저가 필요하면:

```python
from app.auth import get_current_user
from app.models import User

@router.get("/something")
async def something(user: User = Depends(get_current_user)): ...
```

## 프론트엔드 실행

### 웹

Flutter 3.50.3 stable(Dart 3.14.3)과 Chrome에서 확인했다. `frontend/web/`의 플랫폼 파일은 저장소에 포함되어 있다.

```bash
cd frontend
flutter pub get
flutter run -d chrome
```

Windows에서 Edge를 사용하면 `flutter run -d edge`로 실행한다. W2A 상담 시연은 로컬 세션으로 동작하므로 백엔드와 로그인 없이 확인할 수 있다.

### Android·iOS

Android와 iOS 플랫폼 파일은 처음 실행할 때 생성한다.

```bash
cd frontend
flutter create . --project-name lon_app --platforms android,ios
flutter run
```

로컬 API에 연결할 때 Android 에뮬레이터는 `http://10.0.2.2:8000`, iOS 시뮬레이터는 `http://localhost:8000`을 사용한다.
