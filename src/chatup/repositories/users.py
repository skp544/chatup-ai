"""Database access for users."""

from __future__ import annotations

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from chatup.schemas.api import UserResponse


def ensure_user(
    pool: ConnectionPool, user_id: str, display_name: str
) -> UserResponse:
    """Create the user if the ID is unused, then return it.

    An existing user is left unchanged, including its display name.
    """
    with pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO chatup_users (user_id, display_name)
            VALUES (%s, %s)
            ON CONFLICT (user_id) DO NOTHING
            """,
            (user_id, display_name),
        )
        cur.execute(
            "SELECT user_id, display_name FROM chatup_users WHERE user_id = %s",
            (user_id,),
        )
        row = cur.fetchone()

    if row is None:
        raise RuntimeError(f"User {user_id!r} not found after insert")
    return UserResponse(user_id=row["user_id"], display_name=row["display_name"])
