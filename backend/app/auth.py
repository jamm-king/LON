from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import JWT_EXPIRE_MINUTES, JWT_SECRET
from app.db import get_db
from app.models import User

router = APIRouter(prefix="/auth", tags=["auth"])
bearer = HTTPBearer()
ALGORITHM = "HS256"


class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    nickname: str = Field(min_length=1, max_length=50)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    nickname: str


def create_token(user_id: int) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user_id), "exp": exp}, JWT_SECRET, algorithm=ALGORITHM)


async def get_current_user(
    cred: HTTPAuthorizationCredentials = Depends(bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    """다른 모듈 라우터에서 `user: User = Depends(get_current_user)` 로 로그인 유저를 받는다."""
    try:
        user_id = int(jwt.decode(cred.credentials, JWT_SECRET, algorithms=[ALGORITHM])["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(401, "invalid token")
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(401, "invalid token")
    return user


@router.post("/signup", response_model=UserOut, status_code=201)
async def signup(body: SignupIn, db: AsyncSession = Depends(get_db)):
    password = body.password.encode()
    if len(password) > 72:  # bcrypt 는 72바이트까지만 해싱한다
        raise HTTPException(422, "password too long")
    user = User(
        email=body.email.lower(),
        nickname=body.nickname,
        password_hash=bcrypt.hashpw(password, bcrypt.gensalt()).decode(),
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        raise HTTPException(409, "email already registered")
    return user


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not bcrypt.checkpw(body.password.encode(), user.password_hash.encode()):
        raise HTTPException(401, "invalid email or password")
    return TokenOut(access_token=create_token(user.id))


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user
