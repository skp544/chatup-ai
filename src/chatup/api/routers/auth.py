from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from chatup.api.deps import PoolDep
from chatup.schemas.api import LoginRequest, UserResponse
from chatup.services import login_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=UserResponse)
def login(payload: LoginRequest, pool: PoolDep) -> UserResponse:
    user_id = payload.user_id.strip()
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="user_id must not be blank",
        )
    display_name = (payload.display_name or "").strip() or user_id
    return login_user(pool, user_id, display_name)
