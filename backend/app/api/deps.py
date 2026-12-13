from __future__ import annotations

from typing import Optional

from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.session import SessionLocal, get_db
from app.models import User

bearer = HTTPBearer(auto_error=False)

ROLES = ("admin", "supervisor", "viewer")


async def get_current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    token: Optional[str] = Query(default=None, include_in_schema=False),
    db: AsyncSession = Depends(get_db),
) -> User:
    raw = creds.credentials if creds else token
    payload = decode_access_token(raw) if raw else None
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    user = await db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User disabled or removed")
    return user


def require(*roles: str):
    async def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You don't have permission for this action")
        return user
    return checker


# role shortcuts
any_user = get_current_user
staff = require("admin", "supervisor")
admin_only = require("admin")


async def user_from_token(token: Optional[str]) -> Optional[dict]:
    payload = decode_access_token(token) if token else None
    if not payload:
        return None
    async with SessionLocal() as db:
        user = await db.get(User, int(payload["sub"]))
        if user is None or not user.is_active:
            return None
        return {"id": user.id, "username": user.username, "role": user.role, "name": user.full_name}
