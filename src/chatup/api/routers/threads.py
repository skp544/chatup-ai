from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header

from chatup.schemas.api import ThreadResponse

router = APIRouter(prefix="/api/threads", tags=["threads"])


@router.get("/", response_model=list[ThreadResponse])
def list_threads(
    user_id: Annotated[str, Header(alias="X-User-Id")],
) -> list[ThreadResponse]:
    return []
