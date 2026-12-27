"""Thread business logic."""

from __future__ import annotations

from uuid import uuid4

from psycopg_pool import ConnectionPool

from chatup.agents.runtime import AppRuntime
from chatup.repositories import (
    delete_thread,
    ensure_thread,
    ensure_user,
    get_thread,
    list_thread,
    update_thread_title,
)
from chatup.schemas.api import ThreadResponse


class MainThreadDeletionError(Exception):
    """Raised on an attempt to delete a user's main thread."""


def main_thread_id(user_id: str) -> str:
    return f"{user_id}:main"


def get_threads_for_user(pool: ConnectionPool, user_id: str) -> list[ThreadResponse]:
    """Return the user's threads, most recently updated first."""
    return list_thread(pool, user_id)


def create_thread(pool: ConnectionPool, user_id: str, title: str) -> ThreadResponse:
    """Create a thread with a new ID for the user and return it.

    A missing user is created first, with the user ID as its display name.
    """
    ensure_user(pool, user_id, display_name=user_id)
    thread_id = str(uuid4())
    thread = ensure_thread(pool, user_id, thread_id, title)
    if thread is None:
        raise RuntimeError(f"Thread ID {thread_id} is already in use")
    return thread


def rename_thread(
    pool: ConnectionPool, user_id: str, thread_id: str, title: str
) -> ThreadResponse | None:
    """Rename the user's thread. Returns None if the user has no such thread."""
    return update_thread_title(pool, user_id, thread_id, title)


def remove_thread(
    pool: ConnectionPool, runtime: AppRuntime, user_id: str, thread_id: str
) -> bool:
    """Delete the user's thread and its chat history.

    Returns False if the user has no such thread.

    Raises MainThreadDeletionError for the user's main thread.
    """
    if thread_id == main_thread_id(user_id):
        raise MainThreadDeletionError
    if get_thread(pool, user_id, thread_id) is None:
        return False

    # History goes first: if this fails, the thread is still there to retry.
    runtime.delete_chat_history(thread_id)
    return delete_thread(pool, user_id, thread_id)
