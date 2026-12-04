"""Index stats.search_events (user_id, created_at)

For "my statistics": one user's searches in a time window.

Revision ID: 7b2d4e9a0c13
Revises: 3f6a9c2e81d4
Create Date: 2026-12-04 12:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "7b2d4e9a0c13"
down_revision: str | Sequence[str] | None = "3f6a9c2e81d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_search_events_user_id_created_at",
        "search_events",
        ["user_id", "created_at"],
        unique=False,
        schema="stats",
    )


def downgrade() -> None:
    op.drop_index("ix_search_events_user_id_created_at", table_name="search_events", schema="stats")
