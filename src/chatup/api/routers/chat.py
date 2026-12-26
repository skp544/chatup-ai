from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header

from chatup.api.deps import UserIDDep
from chatup.schemas.api import MessageResponse

router = APIRouter(prefix="/api/threads", tags=["chat"])


@router.get("/{thread_id}/messages", response_model=MessageResponse)
def get_messages(
    thread_id: str,
    _user_id: UserIDDep,
) -> MessageResponse:
    return MessageResponse(thread_id=thread_id, messages=[])
