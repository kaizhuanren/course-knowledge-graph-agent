from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import BuildTask, Course, Document, GraphVersion, KnowledgePoint, KnowledgeRelation, QualityIssue, QualityReport, User


def dashboard_data(db: Session, user: User) -> dict:
    course_stmt = select(Course).order_by(Course.updated_at.desc())
    if user.role != "admin":
        course_stmt = course_stmt.where(Course.owner_user_id == user.id)
    courses = db.execute(course_stmt).scalars().all()
    course_ids = [course.id for course in courses]
    if not course_ids:
        return {
            "kpis": {"course_count": 0, "document_count": 0, "knowledge_point_count": 0, "pending_review_count": 0, "failed_task_count": 0},
            "recent_tasks": [],
            "pending_courses": [],
            "health": {"score": 0, "high_risk": 0, "duplicates": 0, "no_evidence": 0, "low_confidence": 0},
        }

    document_count = db.scalar(select(func.count(Document.id)).where(Document.course_id.in_(course_ids))) or 0
    kp_count = db.scalar(select(func.count(KnowledgePoint.id)).where(KnowledgePoint.course_id.in_(course_ids), KnowledgePoint.is_deleted.is_(False))) or 0
    pending_kp = db.scalar(select(func.count(KnowledgePoint.id)).where(KnowledgePoint.course_id.in_(course_ids), KnowledgePoint.status == "pending", KnowledgePoint.is_deleted.is_(False))) or 0
    pending_rel = db.scalar(select(func.count(KnowledgeRelation.id)).where(KnowledgeRelation.course_id.in_(course_ids), KnowledgeRelation.status == "pending", KnowledgeRelation.is_deleted.is_(False))) or 0
    failed_tasks = db.scalar(select(func.count(BuildTask.id)).where(BuildTask.course_id.in_(course_ids), BuildTask.status == "failed")) or 0

    task_rows = db.execute(
        select(BuildTask, Course.course_name)
        .join(Course, Course.id == BuildTask.course_id)
        .where(BuildTask.course_id.in_(course_ids))
        .order_by(BuildTask.updated_at.desc())
        .limit(4)
    ).all()
    recent_tasks = [
        {
            "id": task.id,
            "course_id": task.course_id,
            "course": course_name,
            "stage": task.current_stage,
            "status": task.status,
            "updated_at": task.updated_at,
        }
        for task, course_name in task_rows
    ]

    pending_courses = []
    for course in courses:
        course_pending_kp = db.scalar(select(func.count(KnowledgePoint.id)).where(KnowledgePoint.course_id == course.id, KnowledgePoint.status == "pending", KnowledgePoint.is_deleted.is_(False))) or 0
        course_pending_rel = db.scalar(select(func.count(KnowledgeRelation.id)).where(KnowledgeRelation.course_id == course.id, KnowledgeRelation.status == "pending", KnowledgeRelation.is_deleted.is_(False))) or 0
        version = db.execute(select(GraphVersion).where(GraphVersion.course_id == course.id).order_by(GraphVersion.created_at.desc())).scalars().first()
        pending_courses.append(
            {
                "id": course.id,
                "name": course.course_name,
                "code": course.course_code,
                "subject": course.subject,
                "pending": course_pending_kp,
                "relation": course_pending_rel,
                "score": round(version.quality_score, 1) if version else 0,
                "status": version.status if version else "pending",
            }
        )
    pending_courses.sort(key=lambda item: item["pending"] + item["relation"], reverse=True)

    report_ids = db.execute(select(QualityReport.id).where(QualityReport.course_id.in_(course_ids))).scalars().all()
    health = {"score": 0, "high_risk": 0, "duplicates": 0, "no_evidence": 0, "low_confidence": 0}
    latest_scores = []
    for course_id in course_ids:
        score = db.execute(select(GraphVersion.quality_score).where(GraphVersion.course_id == course_id).order_by(GraphVersion.created_at.desc())).scalar()
        if score is not None:
            latest_scores.append(score)
    if latest_scores:
        health["score"] = round(sum(latest_scores) / len(latest_scores), 1)
    if report_ids:
        issues = db.execute(select(QualityIssue).where(QualityIssue.report_id.in_(report_ids))).scalars().all()
        health["high_risk"] = sum(1 for issue in issues if issue.severity == "high")
        health["duplicates"] = sum(1 for issue in issues if "duplicate" in issue.issue_type)
        health["no_evidence"] = sum(1 for issue in issues if "evidence" in issue.issue_type)
        health["low_confidence"] = sum(1 for issue in issues if "confidence" in issue.issue_type)

    return {
        "kpis": {
            "course_count": len(courses),
            "document_count": document_count,
            "knowledge_point_count": kp_count,
            "pending_review_count": pending_kp + pending_rel,
            "failed_task_count": failed_tasks,
        },
        "recent_tasks": recent_tasks,
        "pending_courses": pending_courses[:4],
        "health": health,
    }
