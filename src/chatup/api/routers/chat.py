from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from chatup.api.deps import PoolDep, RuntimeDep, UserIDDep
from chatup.schemas.api import (
    ChatRequest,
    ChatResponse,
    CompactionSummaryResponse,
    CompactThreadResponse,
    MessageResponse,
)
from chatup.services import (
    ThreadNotFoundError,
    chat_with_agent,
    compact_thread_history,
    get_compaction_summary,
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


@router.get("/{thread_id}/compaction", response_model=CompactionSummaryResponse)
def get_compaction(
    thread_id: str,
    user_id: UserIDDep,
    pool: PoolDep,
    runtime: RuntimeDep,
) -> CompactionSummaryResponse:
    try:
        return get_compaction_summary(pool, runtime, user_id, thread_id)
    except ThreadNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thread not found",
        ) from None


@router.post("/{thread_id}/compact", response_model=CompactThreadResponse)
def compact_thread(
    thread_id: str,
    user_id: UserIDDep,
    pool: PoolDep,
    runtime: RuntimeDep,
) -> CompactThreadResponse:
    try:
        return compact_thread_history(pool, runtime, user_id, thread_id)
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


@router.post("/{thread_id}/chat/stream", response_class=StreamingResponse)
def stream_chat_in_thread(
    thread_id: str,
    payload: ChatRequest,
    user_id: UserIDDep,
    pool: PoolDep,
    runtime: RuntimeDep,
) -> StreamingResponse:
    try:
        events = stream_with_agent(pool, runtime, user_id, thread_id, payload.message)
    except ThreadNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thread not found",
        ) from None
    # The events are already formatted, so they're sent as they are. These
    # headers stop proxies from caching or buffering them.
    return StreamingResponse(
        events,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
