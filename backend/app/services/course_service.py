from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sqlalchemy import delete

from app.db.models import (
    BuildTask,
    Chapter,
    CodeSequence,
    Course,
    Document,
    DocumentAsset,
    DocumentChunk,
    DocumentElement,
    EvidenceLink,
    ExportJob,
    GraphVersion,
    KnowledgePoint,
    KnowledgeRelation,
    QualityIssue,
    QualityReport,
    TaskEvent,
    User,
)
from app.schemas.course import CourseCreate, CourseUpdate
from app.services.audit_service import audit
from app.utils.codes import next_code


def list_courses(db: Session, user: User):
    stmt = select(Course).order_by(Course.created_at.desc())
    if user.role != "admin":
        stmt = stmt.where(Course.owner_user_id == user.id)
    courses = db.execute(stmt).scalars().all()
    for course in courses:
        versions = db.execute(
            select(GraphVersion)
            .where(GraphVersion.course_id == course.id)
            .order_by(GraphVersion.created_at.desc(), GraphVersion.id.desc())
        ).scalars().all()
        selected = None
        if course.active_version_id:
            selected = next((item for item in versions if item.id == course.active_version_id), None)
        if selected is None:
            selected = next((item for item in versions if item.status in {"waiting_review", "draft"}), None)
        if selected is None:
            selected = next((item for item in versions if item.status != "superseded"), None)
        if selected is None and versions:
            selected = versions[0]
        course.workflow_status = selected.status if selected else "draft"
        course.review_version_id = selected.id if selected else None
        course.review_version_code = selected.version_code if selected else None
    return courses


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
    version = GraphVersion(
        course_id=course.id,
        version_code=next_code(db, course, "V"),
        version_name="初始版本",
        status="draft",
        created_by=user.id,
    )
    db.add(version)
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
    course_id = course.id
    task_ids = [row.id for row in db.execute(select(BuildTask.id).where(BuildTask.course_id == course_id)).all()]
    if task_ids:
        db.execute(delete(TaskEvent).where(TaskEvent.task_id.in_(task_ids)))
    db.execute(delete(BuildTask).where(BuildTask.course_id == course_id))
    report_ids = [row.id for row in db.execute(select(QualityReport.id).where(QualityReport.course_id == course_id)).all()]
    if report_ids:
        db.execute(delete(QualityIssue).where(QualityIssue.report_id.in_(report_ids)))
    db.execute(delete(QualityReport).where(QualityReport.course_id == course_id))
    db.execute(delete(ExportJob).where(ExportJob.course_id == course_id))
    db.execute(delete(EvidenceLink).where(EvidenceLink.course_id == course_id))
    db.execute(delete(KnowledgeRelation).where(KnowledgeRelation.course_id == course_id))
    db.execute(delete(KnowledgePoint).where(KnowledgePoint.course_id == course_id))
    db.execute(delete(Chapter).where(Chapter.course_id == course_id))
    db.execute(delete(GraphVersion).where(GraphVersion.course_id == course_id))
    db.execute(delete(DocumentElement).where(DocumentElement.course_id == course_id))
    db.execute(delete(DocumentAsset).where(DocumentAsset.course_id == course_id))
    db.execute(delete(DocumentChunk).where(DocumentChunk.course_id == course_id))
    db.execute(delete(Document).where(Document.course_id == course_id))
    db.execute(delete(CodeSequence).where(CodeSequence.course_id == course_id))
    db.delete(course)
    db.commit()


def course_summary(db: Session, course: Course):
    document_count = db.scalar(select(func.count(Document.id)).where(Document.course_id == course.id)) or 0
    chunk_count = db.scalar(select(func.count(DocumentChunk.id)).where(DocumentChunk.course_id == course.id)) or 0
    # 默认只看最新 draft / waiting_review 版本（与 /graph 行为一致）
    latest_version = db.execute(
        select(GraphVersion).where(
            GraphVersion.course_id == course.id,
            GraphVersion.status.in_(["draft", "waiting_review"]),
        ).order_by(GraphVersion.id.desc()).limit(1)
    ).scalars().first()
    version_filter_ids = [latest_version.id] if latest_version else []
    if version_filter_ids:
        kp_count = db.scalar(
            select(func.count(KnowledgePoint.id)).where(
                KnowledgePoint.course_id == course.id,
                KnowledgePoint.version_id.in_(version_filter_ids),
                KnowledgePoint.is_deleted == False,
            )
        ) or 0
        rel_count = db.scalar(
            select(func.count(KnowledgeRelation.id)).where(
                KnowledgeRelation.course_id == course.id,
                KnowledgeRelation.version_id.in_(version_filter_ids),
                KnowledgeRelation.is_deleted == False,
            )
        ) or 0
        pending = db.scalar(
            select(func.count(KnowledgePoint.id)).where(
                KnowledgePoint.course_id == course.id,
                KnowledgePoint.version_id.in_(version_filter_ids),
                KnowledgePoint.status == "pending",
                KnowledgePoint.is_deleted == False,
            )
        ) or 0
    else:
        kp_count = rel_count = pending = 0
    return {
        "course": course,
        "document_count": document_count,
        "chunk_count": chunk_count,
        "knowledge_point_count": kp_count,
        "relation_count": rel_count,
        "pending_review_count": pending,
        "current_version_id": latest_version.id if latest_version else None,
    }
