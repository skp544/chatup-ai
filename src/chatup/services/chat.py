"""Chat logic, with history saved in Postgres by the agent's checkpointer."""

from __future__ import annotations

from psycopg_pool import ConnectionPool

from chatup.agents.runtime import AppRuntime
from chatup.repositories import get_thread, touch_thread
from chatup.schemas.api import ChatResponse, MessageResponse


class ThreadNotFoundError(Exception):
    """Raised when the user has no thread with the given ID."""


def get_thread_messages(
    pool: ConnectionPool, runtime: AppRuntime, user_id: str, thread_id: str
) -> MessageResponse:
    """Return the saved messages in the user's thread, oldest first.

    Raises ThreadNotFoundError if the thread does not belong to the user.
    """
    if get_thread(pool, user_id, thread_id) is None:
        raise ThreadNotFoundError(thread_id)

    messages = runtime.get_chat_history(user_id, thread_id)
    return MessageResponse(thread_id=thread_id, messages=messages)


def chat_once(
    pool: ConnectionPool,
    runtime: AppRuntime,
    user_id: str,
    thread_id: str,
    message: str,
) -> ChatResponse:
    """Send one message in the user's thread and return the assistant's reply.

    The runtime's checkpointer loads and saves the thread's history.

    Raises ThreadNotFoundError if the thread does not belong to the user.
    """
    if get_thread(pool, user_id, thread_id) is None:
        raise ThreadNotFoundError(thread_id)

    text = runtime.chat(user_id, thread_id, message)
    touch_thread(pool, thread_id)
    return ChatResponse(thread_id=thread_id, text=text)


def chat_with_agent(
    pool: ConnectionPool,
    runtime: AppRuntime,
    user_id: str,
    thread_id: str,
    message: str,
) -> ChatResponse:
    """Send one message to the agent, whose history is saved in Postgres.

    Raises ThreadNotFoundError if the thread does not belong to the user.
    """
    if get_thread(pool, user_id, thread_id) is None:
        raise ThreadNotFoundError(thread_id)

    text = runtime.chat(user_id, thread_id, message)
    touch_thread(pool, thread_id)
    return ChatResponse(thread_id=thread_id, text=text)
