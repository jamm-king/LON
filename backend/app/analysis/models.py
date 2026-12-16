"""B 판독 테이블 (docs/table-specification.md)."""
from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

STATUSES = ("queued", "processing", "ready", "failed", "deleting")


class Analysis(Base):
    __tablename__ = "analyses"
    __table_args__ = (
        UniqueConstraint("object_key", name="uq_analyses_object_key"),
        UniqueConstraint("id", "owner_id", name="uq_analyses_id_owner"),
        CheckConstraint("kind IN ('interest', 'dispute')", name="ck_analyses_kind"),
        CheckConstraint("source_type IN ('txt', 'image')", name="ck_analyses_source_type"),
        CheckConstraint(
            "status IN ('queued', 'processing', 'ready', 'failed', 'deleting')",
            name="ck_analyses_status",
        ),
        CheckConstraint("attempts >= 0", name="ck_analyses_attempts_nonnegative"),
        CheckConstraint(
            "(status = 'processing' AND lease_token IS NOT NULL AND lease_until IS NOT NULL)"
            " OR (status <> 'processing' AND lease_token IS NULL AND lease_until IS NULL)",
            name="ck_analyses_lease",
        ),
        CheckConstraint(
            "(status = 'failed') = (error_code IS NOT NULL)",
            name="ck_analyses_error_code",
        ),
        Index("ix_analyses_owner_created", "owner_id", text("created_at DESC")),
        Index(
            "ix_analyses_queued",
            "created_at",
            "id",
            postgresql_where=text("status = 'queued'"),
        ),
        Index(
            "ix_analyses_processing_lease",
            "lease_until",
            postgresql_where=text("status = 'processing'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'queued'"))
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    lease_token: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(Text)
    trace_id: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AnalysisSummary(Base):
    __tablename__ = "analysis_summaries"
    __table_args__ = (
        CheckConstraint("length(btrim(summary)) > 0", name="ck_analysis_summaries_nonempty"),
    )

    analysis_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AnalysisChunk(Base):
    __tablename__ = "analysis_chunks"
    __table_args__ = (CheckConstraint("ordinal >= 0", name="ck_analysis_chunks_ordinal"),)

    analysis_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    ordinal: Mapped[int] = mapped_column(Integer, primary_key=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding = mapped_column(Vector(), nullable=False)
    model_key: Mapped[str] = mapped_column(Text, nullable=False)


class AnalysisReport(Base):
    __tablename__ = "analysis_reports"
    __table_args__ = (
        CheckConstraint(
            "(score IS NOT NULL AND first_share IS NULL AND second_share IS NULL)"
            " OR (score IS NULL AND first_share IS NOT NULL AND second_share IS NOT NULL"
            " AND first_share BETWEEN 0 AND 100 AND second_share BETWEEN 0 AND 100"
            " AND first_share + second_share = 100)",
            name="ck_analysis_reports_result",
        ),
        CheckConstraint(
            "score IS NULL OR (score >= 0 AND score <= 100)", name="ck_analysis_reports_score"
        ),
        CheckConstraint("jsonb_typeof(stats) = 'object'", name="ck_analysis_reports_stats"),
        CheckConstraint("jsonb_typeof(hints) = 'array'", name="ck_analysis_reports_hints"),
        CheckConstraint("jsonb_typeof(clues) = 'array'", name="ck_analysis_reports_clues"),
    )

    analysis_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("analyses.id", ondelete="CASCADE"), primary_key=True
    )
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[Decimal | None] = mapped_column(Numeric)
    first_share: Mapped[int | None] = mapped_column(SmallInteger)
    second_share: Mapped[int | None] = mapped_column(SmallInteger)
    stats: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    hints: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    clues: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
