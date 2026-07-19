import asyncio
import json
import re
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Set, Tuple

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    BuildTask,
    Chapter,
    Course,
    Document,
    DocumentChunk,
    EvidenceLink,
    GraphVersion,
    KnowledgePoint,
    KnowledgeRelation,
    QualityIssue,
    QualityReport,
    TaskEvent,
    User,
)
from app.db.session import SessionLocal
from app.schemas.task import KGBuildRequest
from app.services.audit_service import audit
from app.utils.codes import next_code
from app.utils.files import normalize_term
from app.utils.json import dumps, loads


class TaskEventBus:
    def __init__(self):
        self._queues: Dict[int, Set[asyncio.Queue]] = {}

    def subscribe(self, task_id: int) -> asyncio.Queue:
        queue = asyncio.Queue()
        self._queues.setdefault(task_id, set()).add(queue)
        return queue

    def unsubscribe(self, task_id: int, queue: asyncio.Queue) -> None:
        queues = self._queues.get(task_id)
        if queues:
            queues.discard(queue)

    async def publish(self, task_id: int, event: TaskEvent) -> None:
        for queue in list(self._queues.get(task_id, set())):
            await queue.put(event.id)


event_bus = TaskEventBus()


def create_build_task(db: Session, user: User, payload: KGBuildRequest) -> BuildTask:
    course = db.get(Course, payload.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="COURSE_NOT_FOUND")
    task = BuildTask(
        task_code=next_code(db, course, "TASK"),
        course_id=payload.course_id,
        requested_by=user.id,
        document_ids_json=dumps(payload.document_ids),
        model_config_id=payload.model_config_id,
        embedding_config_id=payload.embedding_config_id,
        agent_config_id=payload.agent_config_id,
        schema_mode=payload.schema_mode,
        build_options_json=dumps(payload.build_options),
        status="pending",
    )
    db.add(task)
    audit(db, user.id, "create_build_task", course.id, "build_task", None)
    db.commit()
    db.refresh(task)
    return task


def get_task_or_404(db: Session, task_id: int) -> BuildTask:
    task = db.get(BuildTask, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="TASK_NOT_FOUND")
    return task


def list_task_events(db: Session, task_id: int, after_id: int = 0) -> List[TaskEvent]:
    return db.execute(
        select(TaskEvent).where(TaskEvent.task_id == task_id, TaskEvent.id > after_id).order_by(TaskEvent.id)
    ).scalars().all()


async def emit_event(db: Session, task: BuildTask, event_type: str, stage: str, message: str, progress: float, payload=None):
    task.current_stage = stage
    task.progress = progress
    event = TaskEvent(
        task_id=task.id,
        event_type=event_type,
        stage=stage,
        message=message,
        payload_json=dumps({"task_id": task.id, "stage": stage, "message": message, "progress": progress, "payload": payload or {}}),
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    await event_bus.publish(task.id, event)


def _candidate_terms(text: str, limit: int = 6) -> List[str]:
    terms = []
    patterns = [
        r"([\u4e00-\u9fa5A-Za-z0-9]{2,24})(?:是|指|属于|包括|用于|可以|由)",
        r"(?:掌握|理解|学习|介绍|定义|使用)([\u4e00-\u9fa5A-Za-z0-9]{2,24})",
        r"`([^`]{2,32})`",
    ]
    for pattern in patterns:
        for match in re.findall(pattern, text):
            value = match.strip(" ：:，,。.;；、（）()[]【】")
            if len(value) >= 2 and value not in terms:
                terms.append(value)
    if not terms:
        for token in re.findall(r"[\u4e00-\u9fa5A-Za-z0-9]{3,16}", text):
            if token not in terms:
                terms.append(token)
            if len(terms) >= limit:
                break
    return terms[:limit]


def _quote_for(text: str, term: str) -> str:
    idx = text.find(term)
    if idx < 0:
        return text[:180]
    start = max(0, idx - 60)
    end = min(len(text), idx + len(term) + 100)
    return text[start:end]


def _entity_code(db: Session, entity_type: str, entity_id: int) -> str:
    if entity_type == "chapter":
        chapter = db.get(Chapter, entity_id)
        return chapter.chapter_code if chapter else str(entity_id)
    if entity_type == "knowledge_point":
        kp = db.get(KnowledgePoint, entity_id)
        return kp.kp_code if kp else str(entity_id)
    if entity_type == "course":
        course = db.get(Course, entity_id)
        return course.course_code if course else str(entity_id)
    return str(entity_id)


async def run_build_task(task_id: int) -> None:
    db = SessionLocal()
    try:
        task = db.get(BuildTask, task_id)
        if task is None:
            return
        task.status = "running"
        task.started_at = datetime.utcnow()
        db.commit()
        await emit_event(db, task, "task_started", "init", "开始构建课程知识图谱", 2)

        course = db.get(Course, task.course_id)
        version = GraphVersion(
            course_id=course.id,
            version_code=next_code(db, course, "V"),
            version_name="{} 构建版本".format(course.course_name),
            status="draft",
            source_task_id=task.id,
            created_by=task.requested_by,
        )
        db.add(version)
        db.flush()
        task.version_id = version.id
        db.commit()

        document_ids = loads(task.document_ids_json, [])
        docs_stmt = select(Document).where(Document.course_id == course.id)
        if document_ids:
            docs_stmt = docs_stmt.where(Document.id.in_(document_ids))
        documents = db.execute(docs_stmt).scalars().all()
        if not documents:
            raise ValueError("未找到可构建的文档")

        await emit_event(db, task, "parse_started", "parse", "检查文档解析状态", 10)
        chunks = db.execute(
            select(DocumentChunk).where(
                DocumentChunk.course_id == course.id,
                DocumentChunk.document_id.in_([doc.id for doc in documents]),
            )
        ).scalars().all()
        if not chunks:
            raise ValueError("文档尚未解析出 chunk，请先调用文档解析接口")
        await emit_event(db, task, "parse_done", "parse", "文档 chunk 已就绪", 20, {"chunk_count": len(chunks)})

        await emit_event(db, task, "chapter_started", "chapter", "开始识别章节", 25)
        chapter_by_title: Dict[str, Chapter] = {}
        fallback_title = course.course_name
        for idx, chunk in enumerate(chunks):
            title = chunk.chapter_title or fallback_title
            if title not in chapter_by_title:
                chapter = Chapter(
                    chapter_code=next_code(db, course, "CH"),
                    course_id=course.id,
                    version_id=version.id,
                    title=title,
                    level=1,
                    order_index=len(chapter_by_title) + 1,
                    status="pending",
                    confidence=0.75 if chunk.chapter_title else 0.5,
                )
                db.add(chapter)
                db.flush()
                chapter_by_title[title] = chapter
                db.add(
                    EvidenceLink(
                        course_id=course.id,
                        version_id=version.id,
                        entity_type="chapter",
                        entity_id=chapter.id,
                        document_id=chunk.document_id,
                        chunk_id=chunk.id,
                        quote=chunk.text[:180],
                        confidence=chapter.confidence,
                    )
                )
        db.commit()
        await emit_event(db, task, "chapter_done", "chapter", "章节候选已生成", 35, {"chapter_count": len(chapter_by_title)})

        await emit_event(db, task, "extraction_started", "kp_extraction", "开始抽取知识点", 40)
        kp_by_name: Dict[str, KnowledgePoint] = {}
        for chunk in chunks:
            chapter = chapter_by_title.get(chunk.chapter_title or fallback_title)
            for term in _candidate_terms(chunk.text):
                normalized = normalize_term(term)
                if normalized in kp_by_name:
                    continue
                kp = KnowledgePoint(
                    kp_code=next_code(db, course, "KP"),
                    course_id=course.id,
                    version_id=version.id,
                    chapter_id=chapter.id if chapter else None,
                    name=term,
                    normalized_name=normalized,
                    aliases_json="[]",
                    definition=_quote_for(chunk.text, term),
                    difficulty=3,
                    importance="medium",
                    confidence=0.68,
                    status="pending",
                    created_by_agent="rule_kp_extractor",
                )
                db.add(kp)
                db.flush()
                db.add(
                    EvidenceLink(
                        course_id=course.id,
                        version_id=version.id,
                        entity_type="knowledge_point",
                        entity_id=kp.id,
                        document_id=chunk.document_id,
                        chunk_id=chunk.id,
                        quote=_quote_for(chunk.text, term),
                        confidence=0.8,
                    )
                )
                kp_by_name[normalized] = kp
            if len(kp_by_name) and len(kp_by_name) % 20 == 0:
                await emit_event(db, task, "chunk_extracted", "kp_extraction", "知识点抽取进行中", 50, {"kp_count": len(kp_by_name)})
        db.commit()
        await emit_event(db, task, "extraction_done", "kp_extraction", "知识点候选已生成", 62, {"kp_count": len(kp_by_name)})

        await emit_event(db, task, "relation_started", "relation", "开始构建知识关系", 68)
        relations = 0
        for kp in list(kp_by_name.values()):
            if kp.chapter_id:
                chapter = db.get(Chapter, kp.chapter_id)
                rel = KnowledgeRelation(
                    relation_code=next_code(db, course, "REL"),
                    course_id=course.id,
                    version_id=version.id,
                    source_type="chapter",
                    source_id=chapter.id,
                    source_code=chapter.chapter_code,
                    target_type="knowledge_point",
                    target_id=kp.id,
                    target_code=kp.kp_code,
                    relation_type="CONTAINS",
                    description="章节包含知识点",
                    confidence=0.8,
                    status="pending",
                    created_by_agent="rule_relation_builder",
                )
                db.add(rel)
                relations += 1
        kps = list(kp_by_name.values())
        for left, right in zip(kps, kps[1:]):
            rel_type = "PREREQUISITE_OF" if relations % 3 == 0 else "RELATED_TO"
            rel = KnowledgeRelation(
                relation_code=next_code(db, course, "REL"),
                course_id=course.id,
                version_id=version.id,
                source_type="knowledge_point",
                source_id=left.id,
                source_code=left.kp_code,
                target_type="knowledge_point",
                target_id=right.id,
                target_code=right.kp_code,
                relation_type=rel_type,
                description="根据文档顺序生成的候选关系",
                confidence=0.55,
                status="pending",
                created_by_agent="rule_relation_builder",
            )
            db.add(rel)
            db.flush()
            ev = db.execute(
                select(EvidenceLink).where(EvidenceLink.entity_type == "knowledge_point", EvidenceLink.entity_id == left.id)
            ).scalar_one_or_none()
            if ev:
                db.add(
                    EvidenceLink(
                        course_id=course.id,
                        version_id=version.id,
                        entity_type="relation",
                        entity_id=rel.id,
                        document_id=ev.document_id,
                        chunk_id=ev.chunk_id,
                        quote=ev.quote,
                        confidence=0.65,
                    )
                )
            relations += 1
        db.commit()
        await emit_event(db, task, "relation_done", "relation", "关系候选已生成", 78, {"relation_count": relations})

        await emit_event(db, task, "validation_started", "validation", "开始质量检测", 85)
        report = validate_graph(db, course.id, version.id)
        version.quality_score = report.score
        version.summary_json = report.summary_json
        version.status = "waiting_review"
        task.status = "waiting_review"
        task.finished_at = datetime.utcnow()
        db.commit()
        await emit_event(db, task, "validation_done", "validation", "质量检测完成", 94, {"score": report.score})
        await emit_event(db, task, "review_ready", "review", "图谱候选结果已生成，等待教师审核", 100, {"version_id": version.id})
    except Exception as exc:
        task = db.get(BuildTask, task_id)
        if task:
            task.status = "failed"
            task.failed_stage = task.current_stage or "unknown"
            task.error_message = str(exc)[:1000]
            task.finished_at = datetime.utcnow()
            db.commit()
            await emit_event(db, task, "task_failed", task.failed_stage, task.error_message, task.progress)
    finally:
        db.close()


def validate_graph(db: Session, course_id: int, version_id: int) -> QualityReport:
    old_reports = db.execute(select(QualityReport).where(QualityReport.version_id == version_id)).scalars().all()
    for report in old_reports:
        issues = db.execute(select(QualityIssue).where(QualityIssue.report_id == report.id)).scalars().all()
        for issue in issues:
            db.delete(issue)
        db.delete(report)
    db.flush()

    issues = []
    kps = db.execute(
        select(KnowledgePoint).where(KnowledgePoint.course_id == course_id, KnowledgePoint.version_id == version_id, KnowledgePoint.is_deleted == False)
    ).scalars().all()
    relations = db.execute(
        select(KnowledgeRelation).where(KnowledgeRelation.course_id == course_id, KnowledgeRelation.version_id == version_id, KnowledgeRelation.is_deleted == False)
    ).scalars().all()

    by_name: Dict[str, List[KnowledgePoint]] = {}
    for kp in kps:
        by_name.setdefault(kp.normalized_name, []).append(kp)
        evidence_count = db.scalar(
            select(func.count(EvidenceLink.id)).where(EvidenceLink.entity_type == "knowledge_point", EvidenceLink.entity_id == kp.id)
        ) or 0
        if evidence_count == 0:
            issues.append(("no_evidence_kp", "high", "知识点 {} 缺少证据".format(kp.kp_code), "knowledge_point", kp.id))
        if kp.confidence < 0.6:
            issues.append(("low_confidence_kp", "low", "知识点 {} 置信度较低".format(kp.kp_code), "knowledge_point", kp.id))
    for name, duplicates in by_name.items():
        if len(duplicates) > 1:
            issues.append(("duplicate_knowledge_point", "medium", "知识点 {} 存在重复候选".format(name), "knowledge_point", duplicates[0].id))

    kp_rel_ids = set()
    graph: Dict[int, List[int]] = {}
    for rel in relations:
        if rel.source_type == "knowledge_point":
            kp_rel_ids.add(rel.source_id)
        if rel.target_type == "knowledge_point":
            kp_rel_ids.add(rel.target_id)
        evidence_count = db.scalar(select(func.count(EvidenceLink.id)).where(EvidenceLink.entity_type == "relation", EvidenceLink.entity_id == rel.id)) or 0
        if evidence_count == 0 and rel.relation_type != "CONTAINS":
            issues.append(("no_evidence_relation", "medium", "关系 {} 缺少证据".format(rel.relation_code), "relation", rel.id))
        if rel.relation_type == "PREREQUISITE_OF" and rel.source_type == "knowledge_point" and rel.target_type == "knowledge_point":
            graph.setdefault(rel.source_id, []).append(rel.target_id)

    for kp in kps:
        if kp.id not in kp_rel_ids:
            issues.append(("isolated_knowledge_point", "low", "知识点 {} 缺少知识点关系".format(kp.kp_code), "knowledge_point", kp.id))

    def has_cycle() -> bool:
        visiting, visited = set(), set()

        def dfs(node: int) -> bool:
            if node in visiting:
                return True
            if node in visited:
                return False
            visiting.add(node)
            for target in graph.get(node, []):
                if dfs(target):
                    return True
            visiting.remove(node)
            visited.add(node)
            return False

        return any(dfs(node) for node in list(graph))

    if has_cycle():
        issues.append(("prerequisite_cycle", "high", "PREREQUISITE_OF 存在环路", "relation", None))

    score = max(0, 100 - sum({"high": 8, "medium": 4, "low": 1}[severity] for _, severity, _, _, _ in issues))
    report = QualityReport(
        course_id=course_id,
        version_id=version_id,
        score=score,
        summary_json=dumps({"issue_count": len(issues), "knowledge_point_count": len(kps), "relation_count": len(relations)}),
    )
    db.add(report)
    db.flush()
    for issue_type, severity, message, entity_type, entity_id in issues:
        db.add(QualityIssue(report_id=report.id, issue_type=issue_type, severity=severity, message=message, entity_type=entity_type, entity_id=entity_id))
    db.commit()
    db.refresh(report)
    return report
