"""The stats service's table, in schema `stats` (ARCHITECTURE.md §8.2).

One row per search. Popular places and a user's own statistics are both counted from these
rows; nothing is counted in advance. Rows older than 90 days are deleted (`StatsService`).
"""

import datetime as dt
import uuid

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.auth.models import UserRow
from app.core.db import Base


class SearchEventRow(Base):
    __tablename__ = "search_events"
    __table_args__ = (
        # "My statistics": one user's searches in a time window, without reading anyone else's.
        # Also used when an account is deleted (ON DELETE SET NULL finds its rows).
        Index("ix_search_events_user_id_created_at", "user_id", "created_at"),
        {"schema": "stats"},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    # The name as typed; NULL when only an id was given.
    query: Mapped[str | None] = mapped_column(Text)
    # The GeoNames id of the place found, NULL when nothing matched. No foreign key to
    # `weather.locations`: storing a place there may fail without failing the search, and the
    # id stays meaningful anyway (the same place in every language).
    location_id: Mapped[int | None] = mapped_column(BigInteger)
    # NULL for guests. Deleting an account keeps its searches in the counts, without the link.
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey(UserRow.id, ondelete="SET NULL"))
    # Indexed for the daily cleanup, which deletes by age.
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
