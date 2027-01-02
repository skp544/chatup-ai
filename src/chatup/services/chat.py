"""Chat logic, with history saved in Postgres by the agent's checkpointer."""

from __future__ import annotations

from collections.abc import Iterator
from queue import SimpleQueue
from threading import Thread

from psycopg_pool import ConnectionPool

from chatup.agents.runtime import AppRuntime
from chatup.agents.streaming import iter_chat_sse_events
from chatup.repositories import get_thread, touch_thread
from chatup.schemas.api import (
    ChatResponse,
    CompactionSummaryResponse,
    CompactThreadResponse,
    MessageResponse,
)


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


def get_compaction_summary(
    pool: ConnectionPool, runtime: AppRuntime, user_id: str, thread_id: str
) -> CompactionSummaryResponse:
    """Return the summary of the older messages in the user's thread, if any.

    Raises ThreadNotFoundError if the thread does not belong to the user.
    """
    if get_thread(pool, user_id, thread_id) is None:
        raise ThreadNotFoundError(thread_id)

    summary = runtime.get_compaction_summary(user_id, thread_id)
    return CompactionSummaryResponse(
        thread_id=thread_id, has_compaction=summary is not None, summary=summary
    )


def compact_thread_history(
    pool: ConnectionPool, runtime: AppRuntime, user_id: str, thread_id: str
) -> CompactThreadResponse:
    """Summarize the older messages in the user's thread.

    Raises ThreadNotFoundError if the thread does not belong to the user.
    """
    if get_thread(pool, user_id, thread_id) is None:
        raise ThreadNotFoundError(thread_id)

    return runtime.compact_thread(user_id, thread_id)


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


def stream_with_agent(
    pool: ConnectionPool,
    runtime: AppRuntime,
    user_id: str,
    thread_id: str,
    message: str,
) -> Iterator[str]:
    """Send one message to the agent and return its output as server-sent events.

    Raises ThreadNotFoundError right away, before any event, if the thread does not
    belong to the user. Later failures end the stream with an error event. If the
    client disconnects, the reply is still finished and saved.
    """
    if get_thread(pool, user_id, thread_id) is None:
        raise ThreadNotFoundError(thread_id)

    config = runtime.thread_config(user_id, thread_id)

    def on_complete() -> None:
        messages = runtime.agent.get_state(config).values["messages"]
        runtime.memory_runtime.schedule_background(messages, config)
        touch_thread(pool, thread_id)

    return _produce_in_thread(
        iter_chat_sse_events(runtime.agent, message, config, on_complete)
    )


def _produce_in_thread(events: Iterator[str]) -> Iterator[str]:
    """Yield the events while a separate thread produces them.

    The thread always runs to the end. Stopping the agent partway would leave its
    reply half-saved, and the next message would then erase it.
    """
    queue: SimpleQueue[str | None] = SimpleQueue()

    def produce() -> None:
        try:
            for event in events:
                queue.put(event)
        finally:
            queue.put(None)

    Thread(target=produce, daemon=True).start()
    while (event := queue.get()) is not None:
        yield event
