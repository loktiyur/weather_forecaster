"""Create schema stats and table stats.search_events

One row per search, kept for 90 days.

Revision ID: 3f6a9c2e81d4
Revises: 5d1c2a7e9b40
Create Date: 2026-12-03 12:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3f6a9c2e81d4"
down_revision: str | Sequence[str] | None = "5d1c2a7e9b40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA stats")
    op.create_table(
        "search_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("query", sa.Text(), nullable=True),
        sa.Column("location_id", sa.BigInteger(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["auth.users.id"],
            name=op.f("fk_search_events_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_search_events")),
        schema="stats",
    )
    op.create_index(
        op.f("ix_stats_search_events_created_at"),
        "search_events",
        ["created_at"],
        unique=False,
        schema="stats",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_stats_search_events_created_at"), table_name="search_events", schema="stats"
    )
    op.drop_table("search_events", schema="stats")
    op.execute("DROP SCHEMA stats RESTRICT")
