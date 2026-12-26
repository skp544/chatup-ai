"""Thread business logic."""

from __future__ import annotations

from psycopg_pool import ConnectionPool

from chatup.repositories import list_thread
from chatup.schemas.api import ThreadResponse


def get_threads_for_user(pool: ConnectionPool, user_id: str) -> list[ThreadResponse]:
    """Return the user's threads, most recently updated first."""
    return list_thread(pool, user_id)
