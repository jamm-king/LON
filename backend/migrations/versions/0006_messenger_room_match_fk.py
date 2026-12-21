"""messenger: rooms.match_id -> matches.id 외래 키 추가

Revision ID: 0006_messenger_match_fk
Revises: 0005_discovery
Create Date: 2026-12-21
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0006_messenger_match_fk"
down_revision: Union[str, None] = "0005_discovery"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_foreign_key(
        "fk_rooms_match_id_matches",
        "rooms",
        "matches",
        ["match_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_rooms_match_id_matches",
        "rooms",
        type_="foreignkey",
    )
