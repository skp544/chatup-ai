from __future__ import annotations

from fastapi import APIRouter

from chatup.api.deps import UserIDDep
from chatup.schemas.api import MemoryListResponse

router = APIRouter(prefix="/api/memory", tags=["memory"])


@router.get("/", response_model=MemoryListResponse)
def list_memory(_user_id: UserIDDep) -> MemoryListResponse:
    return MemoryListResponse(
        semanticMemory=[],
        episodes=[],
        profile=[],
        procedural=[],
    )
