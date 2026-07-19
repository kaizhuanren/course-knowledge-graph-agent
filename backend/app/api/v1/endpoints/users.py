from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.models import User
from app.db.session import get_db
from app.schemas.user import AdminUserCreate, AdminUserOut, AdminUserUpdate, ResetPasswordPayload
from app.services import user_service


router = APIRouter()


@router.get("", response_model=list[AdminUserOut])
def list_users(
    keyword: str = "",
    role: str = "",
    is_active: Optional[bool] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return user_service.list_users(db, keyword or None, role or None, is_active)


@router.post("", response_model=AdminUserOut)
def create_user(payload: AdminUserCreate, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    return user_service.create_user(db, current_user, payload)


@router.get("/{user_id}", response_model=AdminUserOut)
def get_user(user_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    return user_service.to_out(db, user_service.get_user_or_404(db, user_id))


@router.put("/{user_id}", response_model=AdminUserOut)
def update_user(user_id: int, payload: AdminUserUpdate, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    return user_service.update_user(db, current_user, user_service.get_user_or_404(db, user_id), payload)


@router.post("/{user_id}/activate", response_model=AdminUserOut)
def activate_user(user_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    return user_service.update_user(db, current_user, user_service.get_user_or_404(db, user_id), AdminUserUpdate(is_active=True))


@router.post("/{user_id}/deactivate", response_model=AdminUserOut)
def deactivate_user(user_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    return user_service.update_user(db, current_user, user_service.get_user_or_404(db, user_id), AdminUserUpdate(is_active=False))


@router.post("/{user_id}/reset-password")
def reset_user_password(user_id: int, payload: ResetPasswordPayload, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    user_service.reset_password(db, current_user, user_service.get_user_or_404(db, user_id), payload.new_password)
    return {"message": "ok"}
