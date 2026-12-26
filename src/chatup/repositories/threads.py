"""Database access for chat threads."""

from __future__ import annotations

from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

from chatup.schemas.api import ThreadResponse


def _to_thread(row: DictRow) -> ThreadResponse:
    return ThreadResponse(
        thread_id=row["thread_id"],
        title=row["title"],
        created_at=row["created_at"].isoformat(),
        updated_at=row["updated_at"].isoformat(),
    )


def _clean_title(title: str) -> str:
    """Trim the title and reject a blank one."""
    title = title.strip()
    if not title:
        raise ValueError("Thread title must not be blank")
    return title


def list_thread(pool: ConnectionPool, user_id: str) -> list[ThreadResponse]:
    """Return all threads owned by the user, most recently updated first."""
    with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT thread_id, title, created_at, updated_at
            FROM chatup_threads
            WHERE user_id = %s
            ORDER BY updated_at DESC
            """,
            (user_id,),
        )
        rows = cur.fetchall()

    return [_to_thread(row) for row in rows]


def ensure_thread(
    pool: ConnectionPool, user_id: str, thread_id: str, title: str
) -> ThreadResponse | None:
    """Create the thread if its ID is unused, then return it.

    An existing thread is left unchanged. Returns None if the ID belongs to
    another user's thread. Raises ValueError if the title is blank.
    """
    title = _clean_title(title)
    with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO chatup_threads (thread_id, user_id, title)
            VALUES (%s, %s, %s)
            ON CONFLICT (thread_id) DO NOTHING
            """,
            (thread_id, user_id, title),
        )
        cur.execute(
            """
            SELECT thread_id, title, created_at, updated_at
            FROM chatup_threads
            WHERE thread_id = %s AND user_id = %s
            """,
            (thread_id, user_id),
        )
        row = cur.fetchone()

    return _to_thread(row) if row else None


def update_thread_title(
    pool: ConnectionPool, user_id: str, thread_id: str, title: str
) -> ThreadResponse | None:
    """Rename the user's thread and return it.

    Returns None if the user has no thread with this ID. Raises ValueError if
    the title is blank.
    """
    title = _clean_title(title)
    with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE chatup_threads
            SET title = %s, updated_at = now()
            WHERE thread_id = %s AND user_id = %s
            RETURNING thread_id, title, created_at, updated_at
            """,
            (title, thread_id, user_id),
        )
        row = cur.fetchone()

    return _to_thread(row) if row else None


def touch_thread(pool: ConnectionPool, thread_id: str) -> None:
    """Set the thread's updated_at to now.

    Does not check ownership, so the caller must already have done that.
    """
    with pool.connection() as conn:
        conn.execute(
            "UPDATE chatup_threads SET updated_at = now() WHERE thread_id = %s",
            (thread_id,),
        )


def delete_thread(pool: ConnectionPool, user_id: str, thread_id: str) -> bool:
    """Delete the user's thread.

    Returns False if the user has no thread with this ID.
    """
    with pool.connection() as conn:
        cur = conn.execute(
            "DELETE FROM chatup_threads WHERE thread_id = %s AND user_id = %s",
            (thread_id, user_id),
        )
        return cur.rowcount > 0


def get_thread(
    pool: ConnectionPool, user_id: str, thread_id: str
) -> ThreadResponse | None:
    """Return the user's thread, or None if the user has no thread with this ID."""
    with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT thread_id, title, created_at, updated_at
            FROM chatup_threads
            WHERE thread_id = %s AND user_id = %s
            """,
            (thread_id, user_id),
        )
        row = cur.fetchone()

    return _to_thread(row) if row else None
