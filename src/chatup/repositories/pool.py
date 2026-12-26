"""Database connection pool."""

from __future__ import annotations

from psycopg_pool import ConnectionPool

from chatup.config.settings import get_settings


def create_pool() -> ConnectionPool:
    """Create a new connection pool from the app settings.

    The caller is responsible for closing it.
    """
    settings = get_settings()
    return ConnectionPool(
        conninfo=settings.psycopg_url,
        kwargs={"row_factory": settings.postgres_row_factory},
        min_size=settings.postgres_pool_min_size,
        max_size=settings.postgres_pool_max_size,
        open=settings.postgres_pool_open,
    )
