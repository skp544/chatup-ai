from __future__ import annotations

from fastapi import APIRouter

from chatup.api.deps import PoolDep, UserIDDep
from chatup.schemas.api import ThreadResponse
from chatup.services import get_threads_for_user

router = APIRouter(prefix="/api/threads", tags=["threads"])


@router.get("/", response_model=list[ThreadResponse])
def list_threads(user_id: UserIDDep, pool: PoolDep) -> list[ThreadResponse]:
    return get_threads_for_user(pool, user_id)
