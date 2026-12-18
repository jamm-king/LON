from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, ForeignKeyConstraint, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class CounselSession(Base):
    __tablename__ = "counsel_sessions"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    persona_id: Mapped[str] = mapped_column(Text)
    analysis_id: Mapped[UUID | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        ForeignKeyConstraint(["analysis_id", "owner_id"], ["analyses.id", "analyses.owner_id"]),
        Index("ix_counsel_owner_created", owner_id, created_at.desc()),
        Index("ix_counsel_analysis", "analysis_id"),
    )
