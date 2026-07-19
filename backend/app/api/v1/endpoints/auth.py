from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import PublicUserCreate, TokenOut, UserLogin, UserOut, UserUpdate
from app.services.auth_service import authenticate, make_token, register_user


router = APIRouter()


@router.post("/register", response_model=UserOut)
def register(payload: PublicUserCreate, db: Session = Depends(get_db)):
    return register_user(db, payload)


@router.post("/login", response_model=TokenOut)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    user = authenticate(db, payload)
    return TokenOut(access_token=make_token(user), user=user)


@router.post("/logout")
def logout(current_user: User = Depends(get_current_user)):
    return {"message": "ok"}


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


@router.put("/me", response_model=UserOut)
def update_me(payload: UserUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return current_user
