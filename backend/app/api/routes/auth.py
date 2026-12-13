from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ROLES, admin_only, any_user
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models import User

router = APIRouter(tags=["Auth & Users"])


class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    email: Optional[str] = None
    role: str
    is_active: bool
    must_change_password: bool
    last_login: Optional[datetime] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6)
    full_name: str = ""
    email: Optional[str] = None
    role: str = "viewer"


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    role: Optional[str] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=6)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6)


@router.post("/auth/login")
async def login(body: LoginIn, db: AsyncSession = Depends(get_db)):
    user = (await db.execute(select(User).where(func.lower(User.username) == body.username.strip().lower()))).scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Incorrect username or password")
    if not user.is_active:
        raise HTTPException(403, "This account is disabled")
    user.last_login = datetime.now(timezone.utc)
    await db.commit()
    return {"access_token": create_access_token(user.id, user.role), "token_type": "bearer",
            "user": UserOut.model_validate(user)}


@router.get("/auth/me", response_model=UserOut)
async def me(user: User = Depends(any_user)):
    return user


@router.post("/auth/change-password")
async def change_password(body: PasswordChange, user: User = Depends(any_user), db: AsyncSession = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    await db.commit()
    return {"message": "Password updated"}


@router.get("/users", response_model=list[UserOut])
async def list_users(_: User = Depends(admin_only), db: AsyncSession = Depends(get_db)):
    return (await db.execute(select(User).order_by(User.id))).scalars().all()


@router.post("/users", response_model=UserOut)
async def create_user(body: UserCreate, _: User = Depends(admin_only), db: AsyncSession = Depends(get_db)):
    if body.role not in ROLES:
        raise HTTPException(400, f"Role must be one of {ROLES}")
    exists = (await db.execute(select(User).where(func.lower(User.username) == body.username.lower()))).scalar_one_or_none()
    if exists:
        raise HTTPException(400, "Username already taken")
    user = User(username=body.username.strip(), full_name=body.full_name, email=body.email, role=body.role,
                password_hash=hash_password(body.password))
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.put("/users/{user_id}", response_model=UserOut)
async def update_user(user_id: int, body: UserUpdate, current: User = Depends(admin_only), db: AsyncSession = Depends(get_db)):
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    data = body.model_dump(exclude_unset=True)
    if "role" in data and data["role"] not in ROLES:
        raise HTTPException(400, f"Role must be one of {ROLES}")
    if user.id == current.id and (data.get("role", "admin") != "admin" or data.get("is_active") is False):
        raise HTTPException(400, "You can't demote or disable your own account")
    if data.get("password"):
        user.password_hash = hash_password(data.pop("password"))
    data.pop("password", None)
    for k, v in data.items():
        setattr(user, k, v)
    await db.commit()
    await db.refresh(user)
    return user


@router.delete("/users/{user_id}")
async def delete_user(user_id: int, current: User = Depends(admin_only), db: AsyncSession = Depends(get_db)):
    if user_id == current.id:
        raise HTTPException(400, "You can't delete your own account")
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    await db.delete(user)
    await db.commit()
    return {"message": "User deleted"}
