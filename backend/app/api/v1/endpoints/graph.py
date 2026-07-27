from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_course_access
from app.db.models import Chapter, Course, GraphVersion, KnowledgePoint, KnowledgeRelation, User
from app.db.session import get_db
from app.schemas.graph import (
    ChapterCreate,
    ChapterOut,
    ChapterUpdate,
    GraphOut,
    GraphVersionOut,
    KnowledgePointCreate,
    KnowledgePointMerge,
    KnowledgePointOut,
    KnowledgePointUpdate,
    QualityIssueOut,
    RelationCreate,
    RelationOut,
    RelationUpdate,
    EvidenceOut,
    QualityReportResponse,
    VersionComparison,
)
from app.services import graph_service


router = APIRouter()


@router.get("/courses/{course_id}/chapters", response_model=list[ChapterOut])
def chapters(course_id: int, version_id: Optional[int] = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_course_access(course_id, db, current_user)
    if version_id:
        graph_service.require_version(db, course_id, version_id)
    return graph_service.list_chapters(db, course_id, version_id)


@router.post("/courses/{course_id}/chapters", response_model=ChapterOut)
def create_chapter(course_id: int, payload: ChapterCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    course = require_course_access(course_id, db, current_user)
    return graph_service.create_chapter(db, current_user, course, payload)


@router.put("/chapters/{chapter_id}", response_model=ChapterOut)
def update_chapter(chapter_id: int, payload: ChapterUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    chapter = db.get(Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(status_code=404, detail="CHAPTER_NOT_FOUND")
    require_course_access(chapter.course_id, db, current_user)
    return graph_service.update_chapter(db, current_user, chapter, payload)


@router.delete("/chapters/{chapter_id}")
def delete_chapter(chapter_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    chapter = db.get(Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(status_code=404, detail="CHAPTER_NOT_FOUND")
    require_course_access(chapter.course_id, db, current_user)
    db.delete(chapter)
    db.commit()
    return {"message": "ok"}


@router.post("/chapters/{chapter_id}/approve", response_model=ChapterOut)
def approve_chapter(chapter_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    chapter = db.get(Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(status_code=404, detail="CHAPTER_NOT_FOUND")
    require_course_access(chapter.course_id, db, current_user)
    chapter.status = "approved"
    db.commit()
    db.refresh(chapter)
    return chapter


@router.post("/chapters/{chapter_id}/reject", response_model=ChapterOut)
def reject_chapter(chapter_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    chapter = db.get(Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(status_code=404, detail="CHAPTER_NOT_FOUND")
    require_course_access(chapter.course_id, db, current_user)
    chapter.status = "rejected"
    db.commit()
    db.refresh(chapter)
    return chapter


@router.get("/courses/{course_id}/knowledge-points", response_model=list[KnowledgePointOut])
def knowledge_points(
    course_id: int,
    version_id: Optional[int] = None,
    status: Optional[str] = None,
    keyword: Optional[str] = None,
    all_versions: bool = False,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_course_access(course_id, db, current_user)
    if version_id:
        graph_service.require_version(db, course_id, version_id)
        effective_version = version_id
    elif not all_versions:
        # 默认只看最新 draft / waiting_review 版本（与 /graph 行为一致），排除 superseded
        latest = db.execute(
            select(GraphVersion).where(
                GraphVersion.course_id == course_id,
                GraphVersion.status.in_(["draft", "waiting_review"]),
            ).order_by(GraphVersion.id.desc()).limit(1)
        ).scalars().first()
        effective_version = latest.id if latest else None
    else:
        effective_version = None
    return graph_service.list_kps(db, course_id, effective_version, status, keyword, limit=limit, offset=offset)


@router.post("/courses/{course_id}/knowledge-points", response_model=KnowledgePointOut)
def create_kp(course_id: int, payload: KnowledgePointCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    course = require_course_access(course_id, db, current_user)
    return graph_service.create_kp(db, current_user, course, payload)


@router.get("/knowledge-points/{kp_id}", response_model=KnowledgePointOut)
def get_kp(kp_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None:
        raise HTTPException(status_code=404, detail="KP_NOT_FOUND")
    require_course_access(kp.course_id, db, current_user)
    return kp


@router.put("/knowledge-points/{kp_id}", response_model=KnowledgePointOut)
def update_kp(kp_id: int, payload: KnowledgePointUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None:
        raise HTTPException(status_code=404, detail="KP_NOT_FOUND")
    require_course_access(kp.course_id, db, current_user)
    return graph_service.update_kp(db, current_user, kp, payload)


@router.delete("/knowledge-points/{kp_id}")
def delete_kp(kp_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None:
        raise HTTPException(status_code=404, detail="KP_NOT_FOUND")
    require_course_access(kp.course_id, db, current_user)
    graph_service.delete_kp(db, current_user, kp)
    return {"message": "ok"}


@router.post("/knowledge-points/{kp_id}/approve", response_model=KnowledgePointOut)
def approve_kp(kp_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None:
        raise HTTPException(status_code=404, detail="KP_NOT_FOUND")
    require_course_access(kp.course_id, db, current_user)
    return graph_service.set_kp_status(db, current_user, kp, "approved")


@router.post("/knowledge-points/{kp_id}/reject", response_model=KnowledgePointOut)
def reject_kp(kp_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None:
        raise HTTPException(status_code=404, detail="KP_NOT_FOUND")
    require_course_access(kp.course_id, db, current_user)
    return graph_service.set_kp_status(db, current_user, kp, "rejected")


@router.post("/knowledge-points/batch-approve")
def batch_approve_kp(ids: list[int], db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return {"approved": graph_service.batch_approve_kps(db, current_user, ids)}


@router.get("/knowledge-points/{kp_id}/evidence", response_model=list[EvidenceOut])
def knowledge_point_evidence(kp_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None:
        raise HTTPException(status_code=404, detail="KP_NOT_FOUND")
    require_course_access(kp.course_id, db, current_user)
    return graph_service.list_evidence(db, kp.course_id, "knowledge_point", kp.id)


@router.get("/courses/{course_id}/knowledge-points/duplicates")
def knowledge_point_duplicates(course_id: int, version_id: Optional[int] = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_course_access(course_id, db, current_user)
    if not version_id:
        latest = db.execute(
            select(GraphVersion).where(
                GraphVersion.course_id == course_id,
                GraphVersion.status.in_(["draft", "waiting_review"]),
            ).order_by(GraphVersion.id.desc()).limit(1)
        ).scalars().first()
        version_id = latest.id if latest else None
    return graph_service.duplicate_candidates(db, course_id, version_id)


@router.post("/knowledge-points/merge", response_model=KnowledgePointOut)
def merge_knowledge_points(payload: KnowledgePointMerge, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    master = db.get(KnowledgePoint, payload.master_id)
    if master is None:
        raise HTTPException(status_code=404, detail="KP_NOT_FOUND")
    require_course_access(master.course_id, db, current_user)
    return graph_service.merge_kps(db, current_user, payload)


@router.get("/courses/{course_id}/graph", response_model=GraphOut)
def graph_view(
    course_id: int,
    version_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_course_access(course_id, db, current_user)
    if version_id:
        graph_service.require_version(db, course_id, version_id)
    return graph_service.graph_data(db, course_id, version_id)


@router.get("/courses/{course_id}/graph/quality-report", response_model=QualityReportResponse)
def graph_quality_report(
    course_id: int,
    version_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_course_access(course_id, db, current_user)
    report, issues = graph_service.quality_report(db, course_id, version_id)
    return {"report": report, "issues": issues}


@router.get("/courses/{course_id}/graph/versions", response_model=list[GraphVersionOut])
def graph_versions(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_course_access(course_id, db, current_user)
    return graph_service.list_versions(db, course_id)


@router.get("/courses/{course_id}/graph/versions/compare")
def graph_versions_compare(
    course_id: int,
    base_version_id: int,
    target_version_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_course_access(course_id, db, current_user)
    return graph_service.compare_versions(db, course_id, base_version_id, target_version_id)


@router.post("/courses/{course_id}/graph/versions/{version_id}/activate", response_model=GraphVersionOut)
def graph_version_activate(
    course_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_course_access(course_id, db, current_user)
    version = db.get(GraphVersion, version_id)
    if version is None or version.course_id != course_id:
        raise HTTPException(status_code=404, detail="GRAPH_VERSION_NOT_FOUND")
    return graph_service.activate_graph_version(db, current_user, course_id, version_id)


@router.post("/courses/{course_id}/graph/publish", response_model=GraphVersionOut)
def graph_publish(
    course_id: int,
    version_id: Optional[int] = None,
    payload: Optional[dict] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_course_access(course_id, db, current_user)
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="COURSE_NOT_FOUND")
    effective_version_id = version_id or (payload or {}).get("version_id")
    if not effective_version_id:
        raise HTTPException(status_code=400, detail="VERSION_ID_REQUIRED")
    return graph_service.publish_graph(db, current_user, course, int(effective_version_id))


@router.post("/courses/{course_id}/graph/versions/{version_id}/approve")
def graph_version_approve(
    course_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    course = require_course_access(course_id, db, current_user)
    return graph_service.approve_graph_version(db, current_user, course, version_id)


@router.get("/courses/{course_id}/relations", response_model=list[RelationOut])
def relations(
    course_id: int,
    version_id: Optional[int] = None,
    status: Optional[str] = None,
    all_versions: bool = False,
    limit: int = 100,
    offset: int = 0,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    require_course_access(course_id, db, current_user)
    if version_id:
        graph_service.require_version(db, course_id, version_id)
        effective_version = version_id
    elif not all_versions:
        latest = db.execute(
            select(GraphVersion).where(
                GraphVersion.course_id == course_id,
                GraphVersion.status.in_(["draft", "waiting_review"]),
            ).order_by(GraphVersion.id.desc()).limit(1)
        ).scalars().first()
        effective_version = latest.id if latest else None
    else:
        effective_version = None
    return graph_service.list_relations(db, course_id, effective_version, status, limit=limit, offset=offset)


@router.post("/courses/{course_id}/relations", response_model=RelationOut)
def create_relation(course_id: int, payload: RelationCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    course = require_course_access(course_id, db, current_user)
    return graph_service.create_relation(db, current_user, course, payload)


@router.get("/relations/{relation_id}", response_model=RelationOut)
def get_relation(relation_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(KnowledgeRelation, relation_id)
    if rel is None:
        raise HTTPException(status_code=404, detail="RELATION_NOT_FOUND")
    require_course_access(rel.course_id, db, current_user)
    return rel


@router.put("/relations/{relation_id}", response_model=RelationOut)
def update_relation(relation_id: int, payload: RelationUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(KnowledgeRelation, relation_id)
    if rel is None:
        raise HTTPException(status_code=404, detail="RELATION_NOT_FOUND")
    require_course_access(rel.course_id, db, current_user)
    return graph_service.update_relation(db, current_user, rel, payload)


@router.delete("/relations/{relation_id}")
def delete_relation(relation_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(KnowledgeRelation, relation_id)
    if rel is None:
        raise HTTPException(status_code=404, detail="RELATION_NOT_FOUND")
    require_course_access(rel.course_id, db, current_user)
    rel.is_deleted = True
    db.commit()
    return {"message": "ok"}


@router.post("/relations/{relation_id}/approve", response_model=RelationOut)
def approve_relation(relation_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(KnowledgeRelation, relation_id)
    if rel is None:
        raise HTTPException(status_code=404, detail="RELATION_NOT_FOUND")
    require_course_access(rel.course_id, db, current_user)
    return graph_service.set_relation_status(db, current_user, rel, "approved")


@router.post("/relations/{relation_id}/reject", response_model=RelationOut)
def reject_relation(relation_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(KnowledgeRelation, relation_id)
    if rel is None:
        raise HTTPException(status_code=404, detail="RELATION_NOT_FOUND")
    require_course_access(rel.course_id, db, current_user)
    return graph_service.set_relation_status(db, current_user, rel, "rejected")


@router.post("/relations/{relation_id}/reverse", response_model=RelationOut)
def reverse_relation(relation_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(KnowledgeRelation, relation_id)
    if rel is None:
        raise HTTPException(status_code=404, detail="RELATION_NOT_FOUND")
    require_course_access(rel.course_id, db, current_user)
    return graph_service.reverse_relation(db, current_user, rel)


@router.get("/relations/{relation_id}/evidence", response_model=list[EvidenceOut])
def relation_evidence(relation_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rel = db.get(KnowledgeRelation, relation_id)
    if rel is None:
        raise HTTPException(status_code=404, detail="RELATION_NOT_FOUND")
    require_course_access(rel.course_id, db, current_user)
    return graph_service.list_evidence(db, rel.course_id, "relation", rel.id)


@router.get("/courses/{course_id}/graph", response_model=GraphOut)
def graph(course_id: int, version_id: Optional[int] = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_course_access(course_id, db, current_user)
    return graph_service.graph_data(db, course_id, version_id)


@router.post("/courses/{course_id}/graph/validate")
def validate(course_id: int, version_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_course_access(course_id, db, current_user)
    graph_service.require_version(db, course_id, version_id)
    report = graph_service.validate_graph(db, course_id, version_id) if hasattr(graph_service, "validate_graph") else None
    return {"score": report.score if report else None}


@router.post("/courses/{course_id}/graph/auto-repair")
async def auto_repair(
    course_id: int,
    version_id: int,
    max_rounds: int = 8,
    target_issue_count: int = 9,
    model_config_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """DeepSeek 并发自迭代修复，默认持续到剩余问题小于 10。"""
    from app.services.task_service import auto_repair_version
    require_course_access(course_id, db, current_user)
    graph_service.require_version(db, course_id, version_id)
    result = await auto_repair_version(
        db,
        course_id,
        version_id,
        max_rounds=max_rounds,
        target_issue_count=target_issue_count,
        model_config_id=model_config_id,
        requested_by=current_user.id,
    )
    return result


@router.get("/courses/{course_id}/graph/quality-report", response_model=QualityReportResponse)
def quality_report(course_id: int, version_id: Optional[int] = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_course_access(course_id, db, current_user)
    report, issues = graph_service.quality_report(db, course_id, version_id)
    return {"report": report, "issues": issues}


@router.post("/courses/{course_id}/graph/publish", response_model=GraphVersionOut)
def publish(course_id: int, version_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    course = require_course_access(course_id, db, current_user)
    return graph_service.publish_graph(db, current_user, course, version_id)


@router.get("/courses/{course_id}/graph/versions", response_model=list[GraphVersionOut])
def versions(course_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_course_access(course_id, db, current_user)
    return graph_service.list_versions(db, course_id)


@router.get("/courses/{course_id}/graph/versions/compare", response_model=VersionComparison)
def compare_versions(course_id: int, base_version_id: int, target_version_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_course_access(course_id, db, current_user)
    return graph_service.compare_versions(db, course_id, base_version_id, target_version_id)


@router.get("/courses/{course_id}/graph/versions/{version_id}", response_model=GraphVersionOut)
def version(course_id: int, version_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    require_course_access(course_id, db, current_user)
    item = graph_service.latest_version(db, course_id, version_id)
    if item is None:
        raise HTTPException(status_code=404, detail="GRAPH_VERSION_NOT_FOUND")
    return item


@router.post("/courses/{course_id}/graph/versions/{version_id}/activate", response_model=GraphVersionOut)
def activate_version(course_id: int, version_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    course = require_course_access(course_id, db, current_user)
    return graph_service.activate_graph_version(db, current_user, course, version_id)
