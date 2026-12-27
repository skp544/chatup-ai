from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from chatup.api.deps import PoolDep, RuntimeDep, UserIDDep
from chatup.schemas.api import ChatRequest, ChatResponse, MessageResponse
from chatup.services import ThreadNotFoundError, chat_with_agent, get_thread_messages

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
