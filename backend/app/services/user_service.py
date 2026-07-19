from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import Course, User
from app.schemas.user import AdminUserCreate, AdminUserOut, AdminUserUpdate
from app.services.audit_service import audit


def _active_admin_count(db: Session) -> int:
    return db.scalar(select(func.count(User.id)).where(User.role == "admin", User.is_active.is_(True))) or 0


def get_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="USER_NOT_FOUND")
    return user


def to_out(db: Session, user: User) -> AdminUserOut:
    course_count = db.scalar(select(func.count(Course.id)).where(Course.owner_user_id == user.id)) or 0
    return AdminUserOut(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        full_name=user.full_name,
        is_active=user.is_active,
        course_count=course_count,
        last_active=user.updated_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def list_users(db: Session, keyword=None, role=None, is_active=None) -> list[AdminUserOut]:
    stmt = select(User).order_by(User.created_at.desc())
    if keyword:
        pattern = "%{}%".format(keyword.strip())
        stmt = stmt.where(or_(User.username.ilike(pattern), User.full_name.ilike(pattern), User.email.ilike(pattern)))
    if role:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)
    return [to_out(db, user) for user in db.execute(stmt).scalars().all()]


def create_user(db: Session, actor: User, payload: AdminUserCreate) -> AdminUserOut:
    conditions = [User.username == payload.username]
    if payload.email:
        conditions.append(User.email == payload.email)
    existing = db.execute(select(User).where(or_(*conditions))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="USER_ALREADY_EXISTS")
    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        full_name=payload.full_name,
        is_active=payload.is_active,
    )
    db.add(user)
    try:
        db.flush()
        audit(db, actor.id, "create_user", entity_type="user", entity_id=user.id, after={"username": user.username, "role": user.role})
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="USER_ALREADY_EXISTS") from exc
    db.refresh(user)
    return to_out(db, user)


def update_user(db: Session, actor: User, target: User, payload: AdminUserUpdate) -> AdminUserOut:
    values = payload.model_dump(exclude_unset=True)
    next_role = values.get("role", target.role)
    next_active = values.get("is_active", target.is_active)
    if actor.id == target.id and (next_role != target.role or next_active is False):
        raise HTTPException(status_code=409, detail="CANNOT_CHANGE_OWN_ACCESS")
    if target.role == "admin" and target.is_active and (next_role != "admin" or next_active is False) and _active_admin_count(db) <= 1:
        raise HTTPException(status_code=409, detail="LAST_ADMIN_PROTECTED")
    if "email" in values and values["email"]:
        duplicate = db.execute(select(User).where(User.email == values["email"], User.id != target.id)).scalar_one_or_none()
        if duplicate:
            raise HTTPException(status_code=409, detail="EMAIL_EXISTS")
    before = {"email": target.email, "full_name": target.full_name, "role": target.role, "is_active": target.is_active}
    for field, value in values.items():
        setattr(target, field, value)
    audit(db, actor.id, "update_user", entity_type="user", entity_id=target.id, before=before, after=values)
    db.commit()
    db.refresh(target)
    return to_out(db, target)


def reset_password(db: Session, actor: User, target: User, new_password: str) -> None:
    target.password_hash = hash_password(new_password)
    audit(db, actor.id, "reset_password", entity_type="user", entity_id=target.id)
    db.commit()
