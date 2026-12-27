from langgraph.store.postgres import PostgresStore
from psycopg import Connection
from psycopg.rows import DictRow
from psycopg_pool import ConnectionPool

from chatup.config import Settings


def build_store(settings: Settings) -> PostgresStore:
    """Build a memory store with its own connection pool.

    Creates the store tables if needed. Call store.conn.close() when done.
    """
    pool: ConnectionPool[Connection[DictRow]] = ConnectionPool(
        conninfo=settings.psycopg_url,
        connection_class=Connection[DictRow],
        # PostgresStore needs autocommit and dict rows.
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": settings.postgres_row_factory,
        },
        min_size=settings.postgres_pool_min_size,
        max_size=settings.postgres_pool_max_size,
        open=True,
    )
    store = PostgresStore(pool)
    store.setup()
    return store
