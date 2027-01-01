from __future__ import annotations

from typing import Literal

from fastapi import APIRouter

from chatup.api.deps import RuntimeDep, UserIDDep
from chatup.schemas.api import MemoryListResponse
from chatup.services.memory import list_all_memories, list_memory_by_type

router = APIRouter(prefix="/api/memory", tags=["memory"])


@router.get("/", response_model=MemoryListResponse)
def list_memory(user_id: UserIDDep, runtime: RuntimeDep) -> MemoryListResponse:
    memories = list_all_memories(runtime, user_id)
    return MemoryListResponse(
        semanticMemory=memories["semantic"],
        episodes=memories["episodes"],
        profile=memories["profile"],
        procedural=memories["procedural"],
    )


@router.get("/{memory_type}", response_model=list[dict])
def list_memory_of_type(
    memory_type: Literal["semantic", "episodes", "procedural", "profile"],
    user_id: UserIDDep,
    runtime: RuntimeDep,
) -> list[dict]:
    return list_memory_by_type(runtime, user_id, memory_type)
