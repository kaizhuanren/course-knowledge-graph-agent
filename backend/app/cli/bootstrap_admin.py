import os
from pathlib import Path

from sqlalchemy import select

from app.core.security import hash_password
from app.db.models import Base, User
from app.db.session import SessionLocal, engine


def _password() -> str:
    password_file = os.getenv("BOOTSTRAP_ADMIN_PASSWORD_FILE", "")
    if password_file:
        return Path(password_file).read_text(encoding="utf-8").strip()
    return os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "").strip()


def main() -> None:
    username = os.getenv("BOOTSTRAP_ADMIN_USERNAME", "admin").strip()
    password = _password()
    if not username or not password:
        return
    if len(password) < 12:
        raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD_TOO_SHORT")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing_admin = db.execute(select(User).where(User.role == "admin")).scalar_one_or_none()
        if existing_admin is not None:
            return
        existing_user = db.execute(select(User).where(User.username == username)).scalar_one_or_none()
        if existing_user is not None:
            raise RuntimeError("BOOTSTRAP_ADMIN_USERNAME_EXISTS")
        db.add(
            User(
                username=username,
                password_hash=hash_password(password),
                role="admin",
                full_name="系统管理员",
                is_active=True,
            )
        )
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
