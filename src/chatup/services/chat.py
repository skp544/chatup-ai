"""Chat logic, with history saved in Postgres by the agent's checkpointer."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from queue import SimpleQueue
from threading import Thread

from psycopg_pool import ConnectionPool

from chatup.agents.runtime import AppRuntime
from chatup.repositories import get_thread, touch_thread
from chatup.schemas.api import (
    ChatResponse,
    ChatStreamEvent,
    MessageResponse,
    StreamDoneEvent,
    StreamErrorEvent,
    StreamStartEvent,
    StreamTokenEvent,
    StreamTokenStartEvent,
)

logger = logging.getLogger(__name__)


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


def stream_with_agent(
    pool: ConnectionPool,
    runtime: AppRuntime,
    user_id: str,
    thread_id: str,
    message: str,
) -> Iterator[ChatStreamEvent]:
    """Send one message to the agent and return its reply as a stream of events.

    Raises ThreadNotFoundError right away, before any event, if the thread does not
    belong to the user. Later failures end the stream with an error event. If the
    client disconnects, the reply is still finished and saved.
    """
    if get_thread(pool, user_id, thread_id) is None:
        raise ThreadNotFoundError(thread_id)

    return _produce_in_thread(
        _reply_events(pool, runtime, user_id, thread_id, message)
    )


def _produce_in_thread(events: Iterator[ChatStreamEvent]) -> Iterator[ChatStreamEvent]:
    """Yield the events while a separate thread produces them.

    The thread always runs to the end. Stopping the agent partway would leave its
    reply half-saved, and the next message would then erase it.
    """
    queue: SimpleQueue[ChatStreamEvent | None] = SimpleQueue()

    def produce() -> None:
        try:
            for event in events:
                queue.put(event)
        finally:
            queue.put(None)

    Thread(target=produce, daemon=True).start()
    while (event := queue.get()) is not None:
        yield event


def _reply_events(
    pool: ConnectionPool,
    runtime: AppRuntime,
    user_id: str,
    thread_id: str,
    message: str,
) -> Iterator[ChatStreamEvent]:
    yield StreamStartEvent()
    tokens: list[str] = []
    try:
        for token in runtime.stream_chat(user_id, thread_id, message):
            if not tokens:
                yield StreamTokenStartEvent()
            tokens.append(token)
            yield StreamTokenEvent(content=token)
        touch_thread(pool, thread_id)
    except Exception:
        # The 200 status is already sent, so report the failure in the stream.
        logger.exception("Streaming a reply failed for thread %s", thread_id)
        yield StreamErrorEvent(message="Something went wrong. Please try again.")
        return
    yield StreamDoneEvent(reply="".join(tokens), thread_id=thread_id)
