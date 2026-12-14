# LON (Luv Or Not)

Flutter + FastAPI + PostgreSQL(pgvector) + Redis

[4인 개발 설계 및 요구사항 문서](docs/README.md)

```
LON/
├── docker-compose.yml   # db(pgvector) / redis / api
├── backend/             # FastAPI
│   └── app/
│       ├── main.py      # 앱 생성, 테이블 생성, /health
│       ├── auth.py      # 회원가입 / 로그인(JWT) / 내 정보
│       ├── models.py    # User 테이블
│       ├── db.py        # DB 세션, Redis 클라이언트
│       └── config.py    # 환경변수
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

플랫폼 폴더(android/ios)는 커밋하지 않은 상태라 처음 한 번 생성한다.

```bash
cd frontend
flutter create . --project-name lon_app --platforms android,ios
flutter run
```

에뮬레이터에서 로컬 API 주소: Android `http://10.0.2.2:8000`, iOS 시뮬레이터 `http://localhost:8000`.
