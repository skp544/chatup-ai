"""User business logic."""

from __future__ import annotations

from psycopg_pool import ConnectionPool

from chatup.repositories import ensure_thread, ensure_user
from chatup.schemas.api import UserResponse
from chatup.services.threads import main_thread_id

DEFAULT_THREAD_TITLE = "New Chat"


def login_user(pool: ConnectionPool, user_id: str, display_name: str) -> UserResponse:
    """Ensure the user and their main thread exist, then return the user."""
    # create the user if doesn't exist
    user = ensure_user(pool, user_id, display_name)
    ensure_thread(
        pool, user.user_id, main_thread_id(user.user_id), DEFAULT_THREAD_TITLE
    )
    return user
