"""analysis: analyses, analysis_summaries, analysis_chunks, analysis_reports 추가

Revision ID: 0003_analysis
Revises: 0002_messenger
Create Date: 2026-12-16
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0003_analysis"
down_revision: Union[str, None] = "0002_messenger"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _now() -> sa.Column:
    return sa.text("now()")


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "analyses",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("object_key", sa.Text(), nullable=False),
        sa.Column("source_type", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'queued'"), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("lease_token", sa.UUID(), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("trace_id", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("object_key", name="uq_analyses_object_key"),
        sa.UniqueConstraint("id", "owner_id", name="uq_analyses_id_owner"),
        sa.CheckConstraint("kind IN ('interest', 'dispute')", name="ck_analyses_kind"),
        sa.CheckConstraint("source_type IN ('txt', 'image')", name="ck_analyses_source_type"),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'ready', 'failed', 'deleting')",
            name="ck_analyses_status",
        ),
        sa.CheckConstraint("attempts >= 0", name="ck_analyses_attempts_nonnegative"),
        sa.CheckConstraint(
            "(status = 'processing' AND lease_token IS NOT NULL AND lease_until IS NOT NULL)"
            " OR (status <> 'processing' AND lease_token IS NULL AND lease_until IS NULL)",
            name="ck_analyses_lease",
        ),
        sa.CheckConstraint(
            "(status = 'failed') = (error_code IS NOT NULL)", name="ck_analyses_error_code"
        ),
    )
    op.create_index(
        "ix_analyses_owner_created", "analyses", ["owner_id", sa.text("created_at DESC")]
    )
    op.create_index(
        "ix_analyses_queued",
        "analyses",
        ["created_at", "id"],
        postgresql_where=sa.text("status = 'queued'"),
    )
    op.create_index(
        "ix_analyses_processing_lease",
        "analyses",
        ["lease_until"],
        postgresql_where=sa.text("status = 'processing'"),
    )

    op.create_table(
        "analysis_summaries",
        sa.Column("analysis_id", sa.UUID(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("analysis_id"),
        sa.CheckConstraint("length(btrim(summary)) > 0", name="ck_analysis_summaries_nonempty"),
    )
    op.create_table(
        "analysis_chunks",
        sa.Column("analysis_id", sa.UUID(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(), nullable=False),
        sa.Column("model_key", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("analysis_id", "ordinal"),
        sa.CheckConstraint("ordinal >= 0", name="ck_analysis_chunks_ordinal"),
    )
    op.create_table(
        "analysis_reports",
        sa.Column("analysis_id", sa.UUID(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("score", sa.Numeric(), nullable=True),
        sa.Column("first_share", sa.SmallInteger(), nullable=True),
        sa.Column("second_share", sa.SmallInteger(), nullable=True),
        sa.Column(
            "stats", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column(
            "hints", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "clues", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("analysis_id"),
        sa.CheckConstraint(
            "(score IS NOT NULL AND first_share IS NULL AND second_share IS NULL)"
            " OR (score IS NULL AND first_share IS NOT NULL AND second_share IS NOT NULL"
            " AND first_share BETWEEN 0 AND 100 AND second_share BETWEEN 0 AND 100"
            " AND first_share + second_share = 100)",
            name="ck_analysis_reports_result",
        ),
        sa.CheckConstraint(
            "score IS NULL OR (score >= 0 AND score <= 100)", name="ck_analysis_reports_score"
        ),
        sa.CheckConstraint("jsonb_typeof(stats) = 'object'", name="ck_analysis_reports_stats"),
        sa.CheckConstraint("jsonb_typeof(hints) = 'array'", name="ck_analysis_reports_hints"),
        sa.CheckConstraint("jsonb_typeof(clues) = 'array'", name="ck_analysis_reports_clues"),
    )


def downgrade() -> None:
    op.drop_table("analysis_reports")
    op.drop_table("analysis_chunks")
    op.drop_table("analysis_summaries")
    op.drop_index("ix_analyses_processing_lease", table_name="analyses")
    op.drop_index("ix_analyses_queued", table_name="analyses")
    op.drop_index("ix_analyses_owner_created", table_name="analyses")
    op.drop_table("analyses")
