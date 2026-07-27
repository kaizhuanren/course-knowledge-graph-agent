import json
from difflib import SequenceMatcher
from datetime import datetime
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Chapter,
    Course,
    DocumentAsset,
    DocumentChunk,
    DocumentElement,
    EvidenceLink,
    GraphVersion,
    KnowledgePoint,
    KnowledgeRelation,
    QualityIssue,
    QualityReport,
    User,
)
from app.schemas.graph import (
    ChapterCreate,
    ChapterUpdate,
    KnowledgePointCreate,
    KnowledgePointMerge,
    KnowledgePointUpdate,
    RelationCreate,
    RelationUpdate,
)
from app.services.audit_service import audit
from app.services.task_service import validate_graph
from app.utils.codes import next_code
from app.utils.files import normalize_term
from app.utils.json import dumps, loads


def latest_version(db: Session, course_id: int, version_id: Optional[int] = None) -> Optional[GraphVersion]:
    if version_id:
        version = db.get(GraphVersion, version_id)
        return version if version and version.course_id == course_id else None
    return db.execute(
        select(GraphVersion).where(GraphVersion.course_id == course_id).order_by(GraphVersion.created_at.desc())
    ).scalars().first()


def list_versions(db: Session, course_id: int) -> List[GraphVersion]:
    return db.execute(select(GraphVersion).where(GraphVersion.course_id == course_id).order_by(GraphVersion.created_at.desc())).scalars().all()


def require_version(db: Session, course_id: int, version_id: int) -> GraphVersion:
    version = latest_version(db, course_id, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="GRAPH_VERSION_NOT_FOUND")
    return version


def list_evidence(db: Session, course_id: int, entity_type: str, entity_id: int) -> List[dict]:
    evidence = db.execute(
        select(EvidenceLink).where(
            EvidenceLink.course_id == course_id,
            EvidenceLink.entity_type == entity_type,
            EvidenceLink.entity_id == entity_id,
        ).order_by(EvidenceLink.id)
    ).scalars().all()
    result = []
    for item in evidence:
        chunk = db.get(DocumentChunk, item.chunk_id)
        element = db.get(DocumentElement, item.element_id) if item.element_id else None
        asset_id = item.asset_id or (element.asset_id if element else None)
        asset = db.get(DocumentAsset, asset_id) if asset_id else None
        result.append(
            {
                "id": item.id,
                "course_id": item.course_id,
                "version_id": item.version_id,
                "entity_type": item.entity_type,
                "entity_id": item.entity_id,
                "document_id": item.document_id,
                "chunk_id": item.chunk_id,
                "element_id": item.element_id,
                "asset_id": asset_id,
                "quote": item.quote,
                "confidence": item.confidence,
                "chunk_code": chunk.chunk_code if chunk else None,
                "page_number": (element.page_number if element else None) or (chunk.page_number if chunk else None),
                "slide_number": (element.slide_number if element else None) or (chunk.slide_number if chunk else None),
                "bbox_json": element.bbox_json if element else (asset.bbox_json if asset else None),
                "asset_url": "/api/document-assets/{}/content".format(asset_id) if asset_id else None,
            }
        )
    return result


def list_chapters(db: Session, course_id: int, version_id: Optional[int] = None) -> List[Chapter]:
    stmt = select(Chapter).where(Chapter.course_id == course_id)
    if version_id:
        stmt = stmt.where(Chapter.version_id == version_id)
    return db.execute(stmt.order_by(Chapter.order_index, Chapter.id)).scalars().all()


def create_chapter(db: Session, user: User, course: Course, payload: ChapterCreate) -> Chapter:
    require_version(db, course.id, payload.version_id)
    chapter = Chapter(
        chapter_code=next_code(db, course, "CH"),
        course_id=course.id,
        version_id=payload.version_id,
        title=payload.title,
        level=payload.level,
        parent_id=payload.parent_id,
        order_index=payload.order_index,
        status="pending",
        confidence=1.0,
    )
    db.add(chapter)
    audit(db, user.id, "create_chapter", course.id, "chapter", None)
    db.commit()
    db.refresh(chapter)
    return chapter


def update_chapter(db: Session, user: User, chapter: Chapter, payload: ChapterUpdate) -> Chapter:
    before = {"title": chapter.title, "status": chapter.status}
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(chapter, field, value)
    audit(db, user.id, "update_chapter", chapter.course_id, "chapter", chapter.id, before=before)
    db.commit()
    db.refresh(chapter)
    return chapter


def list_kps(
    db: Session,
    course_id: int,
    version_id: Optional[int] = None,
    status: Optional[str] = None,
    keyword: Optional[str] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
) -> List[KnowledgePoint]:
    stmt = select(KnowledgePoint).where(KnowledgePoint.course_id == course_id, KnowledgePoint.is_deleted == False)
    if version_id:
        stmt = stmt.where(KnowledgePoint.version_id == version_id)
    if status:
        stmt = stmt.where(KnowledgePoint.status == status)
    if keyword:
        stmt = stmt.where(KnowledgePoint.name.contains(keyword))
    stmt = stmt.order_by(KnowledgePoint.id)
    if offset:
        stmt = stmt.offset(offset)
    if limit:
        stmt = stmt.limit(limit)
    return db.execute(stmt).scalars().all()


def create_kp(db: Session, user: User, course: Course, payload: KnowledgePointCreate) -> KnowledgePoint:
    require_version(db, course.id, payload.version_id)
    kp = KnowledgePoint(
        kp_code=next_code(db, course, "KP"),
        course_id=course.id,
        version_id=payload.version_id,
        chapter_id=payload.chapter_id,
        name=payload.name,
        normalized_name=payload.normalized_name or normalize_term(payload.name),
        aliases_json=dumps(payload.aliases),
        definition=payload.definition,
        difficulty=payload.difficulty,
        importance=payload.importance,
        confidence=payload.confidence,
        status="pending",
        created_by_agent="manual",
    )
    db.add(kp)
    audit(db, user.id, "create_kp", course.id, "knowledge_point", None)
    db.commit()
    db.refresh(kp)
    return kp


def update_kp(db: Session, user: User, kp: KnowledgePoint, payload: KnowledgePointUpdate) -> KnowledgePoint:
    before = {"name": kp.name, "status": kp.status}
    values = payload.model_dump(exclude_unset=True)
    aliases = values.pop("aliases", None)
    for field, value in values.items():
        setattr(kp, field, value)
    if aliases is not None:
        kp.aliases_json = dumps(aliases)
    if "name" in values and "normalized_name" not in values:
        kp.normalized_name = normalize_term(kp.name)
    if kp.status == "approved":
        kp.status = "modified"
    audit(db, user.id, "update_kp", kp.course_id, "knowledge_point", kp.id, before=before)
    db.commit()
    db.refresh(kp)
    return kp


def set_kp_status(db: Session, user: User, kp: KnowledgePoint, status: str) -> KnowledgePoint:
    kp.status = status
    audit(db, user.id, "{}_kp".format(status), kp.course_id, "knowledge_point", kp.id)
    db.commit()
    db.refresh(kp)
    return kp


def delete_kp(db: Session, user: User, kp: KnowledgePoint) -> None:
    kp.is_deleted = True
    related = db.execute(
        select(KnowledgeRelation).where(
            KnowledgeRelation.course_id == kp.course_id,
            KnowledgeRelation.is_deleted == False,
            ((KnowledgeRelation.source_type == "knowledge_point") & (KnowledgeRelation.source_id == kp.id))
            | ((KnowledgeRelation.target_type == "knowledge_point") & (KnowledgeRelation.target_id == kp.id)),
        )
    ).scalars().all()
    for rel in related:
        rel.is_deleted = True
    audit(db, user.id, "delete_kp", kp.course_id, "knowledge_point", kp.id)
    db.commit()


def duplicate_candidates(db: Session, course_id: int, version_id: Optional[int] = None) -> List[dict]:
    points = list_kps(db, course_id, version_id)
    candidates = []
    for index, left in enumerate(points):
        for right in points[index + 1:]:
            score = SequenceMatcher(None, left.normalized_name, right.normalized_name).ratio()
            left_aliases = set(loads(left.aliases_json, []))
            right_aliases = set(loads(right.aliases_json, []))
            alias_match = bool({left.name, left.normalized_name} & right_aliases or {right.name, right.normalized_name} & left_aliases)
            if score >= 0.72 or alias_match:
                candidates.append({"left": left, "right": right, "score": 1.0 if alias_match else round(score, 4)})
    return sorted(candidates, key=lambda item: item["score"], reverse=True)


def merge_kps(db: Session, user: User, payload: KnowledgePointMerge) -> KnowledgePoint:
    master = db.get(KnowledgePoint, payload.master_id)
    if master is None or master.is_deleted:
        raise HTTPException(status_code=404, detail="KNOWLEDGE_POINT_NOT_FOUND")
    duplicate_ids = [item for item in dict.fromkeys(payload.duplicate_ids) if item != master.id]
    duplicates = db.execute(
        select(KnowledgePoint).where(KnowledgePoint.id.in_(duplicate_ids), KnowledgePoint.is_deleted.is_(False))
    ).scalars().all()
    if len(duplicates) != len(duplicate_ids) or any(
        item.course_id != master.course_id or item.version_id != master.version_id for item in duplicates
    ):
        raise HTTPException(status_code=422, detail="INVALID_MERGE_CANDIDATES")

    aliases = set(loads(master.aliases_json, []))
    for duplicate in duplicates:
        aliases.add(duplicate.name)
        aliases.update(loads(duplicate.aliases_json, []))
        for evidence in db.execute(
            select(EvidenceLink).where(
                EvidenceLink.entity_type == "knowledge_point", EvidenceLink.entity_id == duplicate.id
            )
        ).scalars():
            evidence.entity_id = master.id
        relations = db.execute(
            select(KnowledgeRelation).where(
                KnowledgeRelation.course_id == master.course_id,
                KnowledgeRelation.version_id == master.version_id,
                KnowledgeRelation.is_deleted.is_(False),
                ((KnowledgeRelation.source_type == "knowledge_point") & (KnowledgeRelation.source_id == duplicate.id))
                | ((KnowledgeRelation.target_type == "knowledge_point") & (KnowledgeRelation.target_id == duplicate.id)),
            )
        ).scalars().all()
        for relation in relations:
            if relation.source_type == "knowledge_point" and relation.source_id == duplicate.id:
                relation.source_id = master.id
                relation.source_code = master.kp_code
            if relation.target_type == "knowledge_point" and relation.target_id == duplicate.id:
                relation.target_id = master.id
                relation.target_code = master.kp_code
            collision = db.execute(
                select(KnowledgeRelation).where(
                    KnowledgeRelation.id != relation.id,
                    KnowledgeRelation.version_id == relation.version_id,
                    KnowledgeRelation.source_type == relation.source_type,
                    KnowledgeRelation.source_id == relation.source_id,
                    KnowledgeRelation.target_type == relation.target_type,
                    KnowledgeRelation.target_id == relation.target_id,
                    KnowledgeRelation.relation_type == relation.relation_type,
                    KnowledgeRelation.is_deleted.is_(False),
                )
            ).scalars().first()
            if collision or relation.source_id == relation.target_id:
                relation.is_deleted = True
        duplicate.is_deleted = True
    aliases.discard(master.name)
    master.aliases_json = dumps(sorted(aliases))
    master.status = "modified"
    audit(
        db,
        user.id,
        "merge_knowledge_points",
        master.course_id,
        "knowledge_point",
        master.id,
        after={"duplicate_ids": duplicate_ids},
    )
    db.commit()
    db.refresh(master)
    return master


def batch_approve_kps(db: Session, user: User, ids: List[int]) -> int:
    count = 0
    for kp in db.execute(select(KnowledgePoint).where(KnowledgePoint.id.in_(ids), KnowledgePoint.is_deleted == False)).scalars():
        evidence = db.execute(select(EvidenceLink).where(EvidenceLink.entity_type == "knowledge_point", EvidenceLink.entity_id == kp.id)).first()
        if evidence:
            kp.status = "approved"
            count += 1
    audit(db, user.id, "batch_approve_kp", None, "knowledge_point", None, after={"count": count})
    db.commit()
    return count


def list_relations(
    db: Session,
    course_id: int,
    version_id: Optional[int] = None,
    status: Optional[str] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
) -> List[KnowledgeRelation]:
    stmt = select(KnowledgeRelation).where(KnowledgeRelation.course_id == course_id, KnowledgeRelation.is_deleted == False)
    if version_id:
        stmt = stmt.where(KnowledgeRelation.version_id == version_id)
    if status:
        stmt = stmt.where(KnowledgeRelation.status == status)
    stmt = stmt.order_by(KnowledgeRelation.id)
    if offset:
        stmt = stmt.offset(offset)
    if limit:
        stmt = stmt.limit(limit)
    return db.execute(stmt).scalars().all()


def _entity_code(db: Session, entity_type: str, entity_id: int, course: Course) -> str:
    if entity_type == "course":
        return course.course_code
    if entity_type == "chapter":
        chapter = db.get(Chapter, entity_id)
        return chapter.chapter_code if chapter else str(entity_id)
    if entity_type == "knowledge_point":
        kp = db.get(KnowledgePoint, entity_id)
        return kp.kp_code if kp else str(entity_id)
    return str(entity_id)


def create_relation(db: Session, user: User, course: Course, payload: RelationCreate) -> KnowledgeRelation:
    require_version(db, course.id, payload.version_id)
    rel = KnowledgeRelation(
        relation_code=next_code(db, course, "REL"),
        course_id=course.id,
        version_id=payload.version_id,
        source_type=payload.source_type,
        source_id=payload.source_id,
        source_code=_entity_code(db, payload.source_type, payload.source_id, course),
        target_type=payload.target_type,
        target_id=payload.target_id,
        target_code=_entity_code(db, payload.target_type, payload.target_id, course),
        relation_type=payload.relation_type,
        description=payload.description,
        confidence=payload.confidence,
        status="pending",
        created_by_agent="manual",
    )
    db.add(rel)
    audit(db, user.id, "create_relation", course.id, "relation", None)
    db.commit()
    db.refresh(rel)
    return rel


def update_relation(db: Session, user: User, rel: KnowledgeRelation, payload: RelationUpdate) -> KnowledgeRelation:
    before = {"relation_type": rel.relation_type, "status": rel.status}
    values = payload.model_dump(exclude_unset=True)
    for field, value in values.items():
        setattr(rel, field, value)
    if rel.status == "approved":
        rel.status = "modified"
    audit(db, user.id, "update_relation", rel.course_id, "relation", rel.id, before=before)
    db.commit()
    db.refresh(rel)
    return rel


def set_relation_status(db: Session, user: User, rel: KnowledgeRelation, status: str) -> KnowledgeRelation:
    rel.status = status
    audit(db, user.id, "{}_relation".format(status), rel.course_id, "relation", rel.id)
    db.commit()
    db.refresh(rel)
    return rel


def reverse_relation(db: Session, user: User, rel: KnowledgeRelation) -> KnowledgeRelation:
    rel.source_type, rel.target_type = rel.target_type, rel.source_type
    rel.source_id, rel.target_id = rel.target_id, rel.source_id
    rel.source_code, rel.target_code = rel.target_code, rel.source_code
    rel.status = "modified"
    audit(db, user.id, "reverse_relation", rel.course_id, "relation", rel.id)
    db.commit()
    db.refresh(rel)
    return rel


def graph_data(db: Session, course_id: int, version_id: Optional[int] = None):
    version = latest_version(db, course_id, version_id)
    if version is None:
        return {"version": None, "nodes": [], "edges": []}
    chapters = list_chapters(db, course_id, version.id)
    kps = list_kps(db, course_id, version.id)
    relations = list_relations(db, course_id, version.id)
    nodes = [
        {"id": ch.chapter_code, "db_id": ch.id, "type": "Chapter", "label": ch.title, "status": ch.status, "confidence": ch.confidence}
        for ch in chapters
    ]
    nodes.extend(
        {"id": kp.kp_code, "db_id": kp.id, "type": "KnowledgePoint", "label": kp.name, "status": kp.status, "confidence": kp.confidence}
        for kp in kps
    )
    edges = [
        {
            "id": rel.relation_code,
            "db_id": rel.id,
            "source": rel.source_code,
            "target": rel.target_code,
            "type": rel.relation_type,
            "status": rel.status,
            "confidence": rel.confidence,
        }
        for rel in relations
    ]
    return {"version": version, "nodes": nodes, "edges": edges}


def quality_report(db: Session, course_id: int, version_id: Optional[int] = None):
    version = latest_version(db, course_id, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="GRAPH_VERSION_NOT_FOUND")
    report = db.execute(
        select(QualityReport).where(QualityReport.version_id == version.id).order_by(QualityReport.created_at.desc())
    ).scalars().first()
    if report is None:
        report = validate_graph(db, course_id, version.id)
    issues = db.execute(select(QualityIssue).where(QualityIssue.report_id == report.id).order_by(QualityIssue.id)).scalars().all()
    return report, issues


def publish_graph(db: Session, user: User, course: Course, version_id: int) -> GraphVersion:
    version = db.get(GraphVersion, version_id)
    if version is None or version.course_id != course.id:
        raise HTTPException(status_code=404, detail="GRAPH_VERSION_NOT_FOUND")
    approved_count = len([kp for kp in list_kps(db, course.id, version.id, status="approved")])
    if approved_count < 1:
        raise HTTPException(status_code=400, detail="至少需要 1 个已审核通过的知识点才能发布")
    report = validate_graph(db, course.id, version.id)
    high_issues = db.execute(select(QualityIssue).where(QualityIssue.report_id == report.id, QualityIssue.severity == "high")).scalars().all()
    blocking = [issue for issue in high_issues if issue.issue_type in {"no_evidence_kp", "prerequisite_cycle"}]
    if blocking:
        raise HTTPException(status_code=409, detail="发布前强校验未通过")
    previous = db.execute(select(GraphVersion).where(GraphVersion.course_id == course.id, GraphVersion.status == "published")).scalars().all()
    for item in previous:
        item.status = "archived"
    version.status = "published"
    version.published_by = user.id
    version.published_at = datetime.utcnow()
    course.active_version_id = version.id
    audit(db, user.id, "publish_graph", course.id, "graph_version", version.id)
    db.commit()
    db.refresh(version)
    return version


def approve_graph_version(
    db: Session,
    user: User,
    course: Course,
    version_id: int,
) -> dict:
    """Approve every remaining pending entity in a reviewable graph version."""
    version = require_version(db, course.id, version_id)
    if version.status not in {"draft", "waiting_review"}:
        raise HTTPException(status_code=409, detail="GRAPH_VERSION_NOT_REVIEWABLE")

    chapter_count = (
        db.query(Chapter)
        .filter(Chapter.version_id == version.id, Chapter.status == "pending")
        .update({"status": "approved"}, synchronize_session=False)
    )
    knowledge_point_count = (
        db.query(KnowledgePoint)
        .filter(
            KnowledgePoint.version_id == version.id,
            KnowledgePoint.status == "pending",
            KnowledgePoint.is_deleted.is_(False),
        )
        .update({"status": "approved"}, synchronize_session=False)
    )
    relation_count = (
        db.query(KnowledgeRelation)
        .filter(
            KnowledgeRelation.version_id == version.id,
            KnowledgeRelation.status == "pending",
            KnowledgeRelation.is_deleted.is_(False),
        )
        .update({"status": "approved"}, synchronize_session=False)
    )
    version.status = "waiting_review"
    counts = {
        "chapters": int(chapter_count),
        "knowledge_points": int(knowledge_point_count),
        "relations": int(relation_count),
    }
    audit(
        db,
        user.id,
        "approve_graph_version",
        course.id,
        "graph_version",
        version.id,
        after=counts,
    )
    db.commit()
    validate_graph(db, course.id, version.id)
    return {
        "version_id": version.id,
        "status": version.status,
        "approved": counts,
        "approved_total": sum(counts.values()),
    }


def activate_graph_version(db: Session, user: User, course: Course, version_id: int) -> GraphVersion:
    version = latest_version(db, course.id, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="GRAPH_VERSION_NOT_FOUND")
    if version.status not in {"published", "archived"}:
        raise HTTPException(status_code=409, detail="ONLY_PUBLISHED_VERSION_CAN_BE_ACTIVATED")
    current = latest_version(db, course.id, course.active_version_id) if course.active_version_id else None
    if current and current.id != version.id and current.status == "published":
        current.status = "archived"
    version.status = "published"
    course.active_version_id = version.id
    audit(db, user.id, "activate_graph_version", course.id, "graph_version", version.id)
    db.commit()
    db.refresh(version)
    return version


def compare_versions(db: Session, course_id: int, base_id: int, target_id: int) -> dict:
    base = latest_version(db, course_id, base_id)
    target = latest_version(db, course_id, target_id)
    if base is None or target is None:
        raise HTTPException(status_code=404, detail="GRAPH_VERSION_NOT_FOUND")
    base_kps = {item.normalized_name: item.kp_code for item in list_kps(db, course_id, base.id)}
    target_kps = {item.normalized_name: item.kp_code for item in list_kps(db, course_id, target.id)}
    def relation_keys(version_id: int) -> set[str]:
        return {
            "{}:{}:{}".format(item.source_code, item.relation_type, item.target_code)
            for item in list_relations(db, course_id, version_id)
        }
    base_relations = relation_keys(base.id)
    target_relations = relation_keys(target.id)
    return {
        "base_version_id": base.id,
        "target_version_id": target.id,
        "added_knowledge_points": sorted(target_kps.keys() - base_kps.keys()),
        "removed_knowledge_points": sorted(base_kps.keys() - target_kps.keys()),
        "added_relations": sorted(target_relations - base_relations),
        "removed_relations": sorted(base_relations - target_relations),
    }
