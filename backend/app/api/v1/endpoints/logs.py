from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.db.models import AuditLog, CallLog, User
from app.db.session import get_db
from app.schemas.common import AuditLogOut, CallLogOut


router = APIRouter()


@router.get("/audit-logs", response_model=list[AuditLogOut])
def audit_logs(db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    return db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(200)).scalars().all()


@router.get("/call-logs", response_model=list[CallLogOut])
def call_logs(db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    return db.execute(select(CallLog).order_by(CallLog.created_at.desc()).limit(200)).scalars().all()
