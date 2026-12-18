"""Store counsel metadata. Conversation state lives in Redis."""
import sqlalchemy as sa
from alembic import op

revision = "0004_counsel"
down_revision = "0003_analysis"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "counsel_sessions",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("persona_id", sa.Text(), nullable=False),
        sa.Column("analysis_id", sa.UUID()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("invalidated_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["analysis_id", "owner_id"], ["analyses.id", "analyses.owner_id"]),
    )
    op.create_index("ix_counsel_owner_created", "counsel_sessions", ["owner_id", sa.text("created_at DESC")])
    op.create_index("ix_counsel_analysis", "counsel_sessions", ["analysis_id"])


def downgrade() -> None:
    op.drop_table("counsel_sessions")
