from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_course_access
from app.db.models import User
from app.db.session import get_db
from app.schemas.course import CourseCreate, CourseOut, CourseSummary, CourseUpdate
from app.services import course_service


router = APIRouter()


@router.get("", response_model=list[CourseOut])
def list_courses(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return course_service.list_courses(db, current_user)


@router.post("", response_model=CourseOut)
def create_course(payload: CourseCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return course_service.create_course(db, current_user, payload)


@router.get("/{course_id}", response_model=CourseOut)
def get_course(course_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return require_course_access(course_id, db, current_user)


@router.put("/{course_id}", response_model=CourseOut)
def update_course(course_id: int, payload: CourseUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    course = require_course_access(course_id, db, current_user)
    return course_service.update_course(db, current_user, course, payload)


@router.delete("/{course_id}")
def delete_course(course_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    course = require_course_access(course_id, db, current_user)
    course_service.delete_course(db, current_user, course)
    return {"message": "ok"}


@router.get("/{course_id}/summary", response_model=CourseSummary)
def summary(course_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    course = require_course_access(course_id, db, current_user)
    return course_service.course_summary(db, course)
