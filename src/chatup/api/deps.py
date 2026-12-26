from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from psycopg_pool import ConnectionPool

from chatup.agents.runtime import AppRuntime


def require_user_id(
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> str:
    user_id = (x_user_id or "").strip()
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-User-Id header",
        )
    return user_id


def get_pool(request: Request) -> ConnectionPool:
    return request.app.state.pool


def get_runtime(request: Request) -> AppRuntime:
    return request.app.state.runtime


def shutdown_runtime() -> None:
    return None


UserIDDep = Annotated[str, Depends(require_user_id)]
PoolDep = Annotated[ConnectionPool, Depends(get_pool)]
RuntimeDep = Annotated[AppRuntime, Depends(get_runtime)]
