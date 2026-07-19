from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Course, Document, DocumentChunk, KnowledgePoint, KnowledgeRelation, User
from app.schemas.course import CourseCreate, CourseUpdate
from app.services.audit_service import audit


def list_courses(db: Session, user: User):
    stmt = select(Course).order_by(Course.created_at.desc())
    if user.role != "admin":
        stmt = stmt.where(Course.owner_user_id == user.id)
    return db.execute(stmt).scalars().all()


def create_course(db: Session, user: User, payload: CourseCreate) -> Course:
    course = Course(
        course_code=payload.course_code.upper(),
        course_name=payload.course_name,
        subject=payload.subject,
        description=payload.description,
        owner_user_id=user.id,
        visibility=payload.visibility,
    )
    db.add(course)
    db.flush()
    audit(db, user.id, "create_course", course.id, "course", course.id)
    db.commit()
    db.refresh(course)
    return course


def update_course(db: Session, user: User, course: Course, payload: CourseUpdate) -> Course:
    before = {"course_code": course.course_code, "course_name": course.course_name}
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "course_code" and value is not None:
            value = value.upper()
        setattr(course, field, value)
    audit(db, user.id, "update_course", course.id, "course", course.id, before=before)
    db.commit()
    db.refresh(course)
    return course


def delete_course(db: Session, user: User, course: Course) -> None:
    audit(db, user.id, "delete_course", course.id, "course", course.id)
    db.delete(course)
    db.commit()


def course_summary(db: Session, course: Course):
    document_count = db.scalar(select(func.count(Document.id)).where(Document.course_id == course.id)) or 0
    chunk_count = db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.course_id == course.id)) or 0
    kp_count = db.scalar(select(func.count(KnowledgePoint.id)).where(KnowledgePoint.course_id == course.id, KnowledgePoint.is_deleted == False)) or 0
    rel_count = db.scalar(select(func.count(KnowledgeRelation.id)).where(KnowledgeRelation.course_id == course.id, KnowledgeRelation.is_deleted == False)) or 0
    pending = db.scalar(
        select(func.count(KnowledgePoint.id)).where(
            KnowledgePoint.course_id == course.id,
            KnowledgePoint.status == "pending",
            KnowledgePoint.is_deleted == False,
        )
    ) or 0
    return {
        "course": course,
        "document_count": document_count,
        "chunk_count": chunk_count,
        "knowledge_point_count": kp_count,
        "relation_count": rel_count,
        "pending_review_count": pending,
    }
