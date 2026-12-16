"""messenger: rooms 및 messages 테이블 추가

Revision ID: 0002_messenger
Revises: 0001_baseline
Create Date: 2026-12-16
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_messenger"
down_revision: Union[str, None] = "0001_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # TODO(W2D): D의 matches 테이블 병합 후 rooms.match_id -> matches.id 외래 키 마이그레이션 추가
    op.create_table(
        "rooms",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("match_id", sa.UUID(), nullable=False),
        sa.Column("last_seq", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("match_id", name="uq_rooms_match_id"),
        sa.CheckConstraint("last_seq >= 0", name="ck_rooms_last_seq_nonnegative"),
    )
    op.create_table(
        "messages",
        sa.Column("room_id", sa.UUID(), nullable=False),
        sa.Column("seq", sa.BigInteger(), nullable=False),
        sa.Column("sender_id", sa.Integer(), nullable=False),
        sa.Column("client_message_id", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["room_id"], ["rooms.id"]),
        sa.ForeignKeyConstraint(["sender_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("room_id", "seq"),
        sa.UniqueConstraint(
            "room_id",
            "sender_id",
            "client_message_id",
            name="uq_messages_room_sender_client_id",
        ),
        sa.CheckConstraint("seq > 0", name="ck_messages_seq_positive"),
        sa.CheckConstraint(
            "length(btrim(client_message_id)) > 0",
            name="ck_messages_client_id_nonempty",
        ),
        sa.CheckConstraint("length(btrim(text)) > 0", name="ck_messages_text_nonempty"),
    )
    op.create_index("ix_messages_sender_id", "messages", ["sender_id"])


def downgrade() -> None:
    op.drop_index("ix_messages_sender_id", table_name="messages")
    op.drop_table("messages")
    op.drop_table("rooms")
