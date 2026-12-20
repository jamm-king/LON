"""D 매칭 테이블 (docs/table-specification.md matches)."""
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (
        # 자기 매칭 방지와 쌍의 순서 고정
        CheckConstraint("user_a < user_b", name="ck_matches_user_order"),
        Index("ix_matches_user_a_created", "user_a", text("created_at DESC")),
        Index("ix_matches_user_b_created", "user_b", text("created_at DESC")),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_a: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    user_b: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    can_chat: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
