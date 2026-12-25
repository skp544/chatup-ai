from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header

from chatup.schemas.api import MessageResponse

router = APIRouter(prefix="/api/threads", tags=["chat"])


@router.get("/{thread_id}/messages", response_model=MessageResponse)
def get_messages(
    thread_id: str,
    user_id: Annotated[str, Header(alias="X-User-Id")],
) -> MessageResponse:
    return MessageResponse(thread_id=thread_id, messages=[])
