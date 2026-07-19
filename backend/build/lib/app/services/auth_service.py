from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import User
from app.schemas.auth import UserCreate, UserLogin


def register_user(db: Session, payload: UserCreate) -> User:
    existing = db.execute(select(User).where(User.username == payload.username)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="USERNAME_EXISTS")
    if payload.role not in {"admin", "teacher", "student"}:
        raise HTTPException(status_code=422, detail="INVALID_ROLE")
    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        full_name=payload.full_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, payload: UserLogin) -> User:
    user = db.execute(select(User).where(User.username == payload.username)).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="UNAUTHORIZED")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="USER_DISABLED")
    return user


def make_token(user: User) -> str:
    return create_access_token(str(user.id), {"username": user.username, "role": user.role})
