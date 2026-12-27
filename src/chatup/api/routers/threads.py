from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from chatup.api.deps import PoolDep, RuntimeDep, UserIDDep
from chatup.schemas.api import ThreadCreate, ThreadResponse, ThreadUpdate
from chatup.services import (
    MainThreadDeletionError,
    create_thread,
    get_threads_for_user,
    remove_thread,
    rename_thread,
)

router = APIRouter(prefix="/api/threads", tags=["threads"])


@router.get("/", response_model=list[ThreadResponse])
def list_threads(user_id: UserIDDep, pool: PoolDep) -> list[ThreadResponse]:
    return get_threads_for_user(pool, user_id)


@router.post("/", response_model=ThreadResponse, status_code=status.HTTP_201_CREATED)
def create_new_thread(
    payload: ThreadCreate, user_id: UserIDDep, pool: PoolDep
) -> ThreadResponse:
    return create_thread(pool, user_id, payload.title)


@router.patch("/{thread_id}", response_model=ThreadResponse)
def update_thread(
    thread_id: str, payload: ThreadUpdate, user_id: UserIDDep, pool: PoolDep
) -> ThreadResponse:
    thread = rename_thread(pool, user_id, thread_id, payload.title)
    if thread is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thread not found",
        )
    return thread


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_thread(
    thread_id: str, user_id: UserIDDep, pool: PoolDep, runtime: RuntimeDep
) -> None:
    try:
        deleted = remove_thread(pool, runtime, user_id, thread_id)
    except MainThreadDeletionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The main thread cannot be deleted",
        ) from None
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thread not found",
        )
