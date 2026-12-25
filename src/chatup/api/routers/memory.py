from __future__ import annotations

from fastapi import APIRouter

from chatup.schemas.api import MemoryListResponse

router = APIRouter(prefix="/api/memory", tags=["memory"])


@router.get("/", response_model=MemoryListResponse)
def list_memory(user_id: str) -> MemoryListResponse:
    return MemoryListResponse(
        semanticMemory=[],
        episodes=[],
        profile=[],
        procedural=[],
    )
