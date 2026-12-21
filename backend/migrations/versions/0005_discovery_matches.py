"""D matches 테이블

Revision ID: 0005_discovery
Revises: 0004_counsel
Create Date: 2026-12-20
"""
import sqlalchemy as sa
from alembic import op

revision = "0005_discovery"
down_revision = "0004_counsel"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "matches",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("user_a", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("user_b", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("can_chat", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("user_a < user_b", name="ck_matches_user_order"),
    )
    op.create_index("ix_matches_user_a_created", "matches", ["user_a", sa.text("created_at DESC")])
    op.create_index("ix_matches_user_b_created", "matches", ["user_b", sa.text("created_at DESC")])


def downgrade() -> None:
    op.drop_table("matches")
