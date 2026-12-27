from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.sse import EventSourceResponse

from chatup.api.deps import PoolDep, RuntimeDep, UserIDDep
from chatup.schemas.api import (
    ChatRequest,
    ChatResponse,
    ChatStreamEvent,
    MessageResponse,
)
from chatup.services import (
    ThreadNotFoundError,
    chat_with_agent,
    get_thread_messages,
    stream_with_agent,
)

router = APIRouter(prefix="/api/threads", tags=["chat"])


@router.get("/{thread_id}/messages", response_model=MessageResponse)
def get_messages(
    thread_id: str,
    user_id: UserIDDep,
    pool: PoolDep,
    runtime: RuntimeDep,
) -> MessageResponse:
    try:
        return get_thread_messages(pool, runtime, user_id, thread_id)
    except ThreadNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thread not found",
        ) from None


@router.post("/{thread_id}/chat", response_model=ChatResponse)
def chat_in_thread(
    thread_id: str,
    payload: ChatRequest,
    user_id: UserIDDep,
    pool: PoolDep,
    runtime: RuntimeDep,
) -> ChatResponse:
    try:
        return chat_with_agent(pool, runtime, user_id, thread_id, payload.message)
    except ThreadNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thread not found",
        ) from None


def start_reply_stream(
    thread_id: str,
    payload: ChatRequest,
    user_id: UserIDDep,
    pool: PoolDep,
    runtime: RuntimeDep,
) -> Iterator[ChatStreamEvent]:
    """Start the reply stream, or fail with 404.

    This is a dependency because an SSE route sends its 200 status before its own
    body runs.
    """
    try:
        return stream_with_agent(pool, runtime, user_id, thread_id, payload.message)
    except ThreadNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thread not found",
        ) from None


@router.post("/{thread_id}/chat/stream", response_class=EventSourceResponse)
def stream_chat_in_thread(
    events: Annotated[Iterator[ChatStreamEvent], Depends(start_reply_stream)],
) -> Iterator[ChatStreamEvent]:
    yield from events
