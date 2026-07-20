import asyncio
import json
import re
from difflib import SequenceMatcher
from datetime import datetime
from typing import Dict, Iterable, List, Optional, Set, Tuple

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from pydantic import BaseModel, TypeAdapter, ValidationError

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
from app.integrations.llm.client import OpenAICompatibleClient, resolve_config
from app.schemas.task import KGBuildRequest
from app.services import agent_config_service, document_service
from app.services.audit_service import audit
from app.utils.codes import next_code
from app.utils.files import normalize_term
from app.utils.json import dumps, loads


class TaskCancelled(Exception):
    pass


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
running_tasks: Dict[int, asyncio.Task] = {}


def launch_build_task(task_id: int) -> asyncio.Task:
    existing = running_tasks.get(task_id)
    if existing and not existing.done():
        return existing
    task = asyncio.create_task(run_build_task(task_id))
    running_tasks[task_id] = task
    task.add_done_callback(lambda _: running_tasks.pop(task_id, None))
    return task


def request_task_cancellation(task_id: int) -> None:
    running = running_tasks.get(task_id)
    if running and not running.done():
        running.cancel()


def recover_incomplete_tasks() -> List[int]:
    db = SessionLocal()
    try:
        tasks = db.execute(
            select(BuildTask).where(BuildTask.status.in_(["pending", "running"]))
        ).scalars().all()
        for task in tasks:
            task.status = "pending"
            task.error_message = "服务重启后自动恢复"
        db.commit()
        return [task.id for task in tasks]
    finally:
        db.close()


def _reset_partial_version(db: Session, task: BuildTask) -> None:
    if not task.version_id:
        return
    version_id = task.version_id
    report_ids = db.execute(
        select(QualityReport.id).where(QualityReport.version_id == version_id)
    ).scalars().all()
    if report_ids:
        db.execute(delete(QualityIssue).where(QualityIssue.report_id.in_(report_ids)))
    db.execute(delete(QualityReport).where(QualityReport.version_id == version_id))
    db.execute(delete(EvidenceLink).where(EvidenceLink.version_id == version_id))
    db.execute(delete(KnowledgeRelation).where(KnowledgeRelation.version_id == version_id))
    db.execute(delete(KnowledgePoint).where(KnowledgePoint.version_id == version_id))
    db.execute(delete(Chapter).where(Chapter.version_id == version_id))
    db.execute(delete(GraphVersion).where(GraphVersion.id == version_id))
    task.version_id = None
    db.commit()


class ExtractedKnowledgePoint(BaseModel):
    name: str
    chapter: str = ""
    definition: str = ""
    source_chunk_id: int
    evidence_quote: str


class ExtractedRelation(BaseModel):
    source: str
    target: str
    relation_type: str
    description: str = ""


KP_LIST_ADAPTER = TypeAdapter(List[ExtractedKnowledgePoint])
RELATION_LIST_ADAPTER = TypeAdapter(List[ExtractedRelation])


def create_build_task(db: Session, user: User, payload: KGBuildRequest) -> BuildTask:
    course = db.get(Course, payload.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="COURSE_NOT_FOUND")
    agent_config = agent_config_service.resolve_config(db, payload.agent_config_id)
    agent_config.usage_count += 1
    task = BuildTask(
        task_code=next_code(db, course, "TASK"),
        course_id=payload.course_id,
        requested_by=user.id,
        document_ids_json=dumps(payload.document_ids),
        model_config_id=payload.model_config_id,
        embedding_config_id=payload.embedding_config_id,
        agent_config_id=agent_config.id,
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
        payload_json="{}",
    )
    db.add(event)
    db.flush()
    event.payload_json = dumps(
        {
            "id": event.id,
            "task_id": task.id,
            "event_type": event_type,
            "stage": stage,
            "message": message,
            "progress": progress,
            "payload": payload or {},
            "created_at": event.created_at.isoformat() if event.created_at else datetime.utcnow().isoformat(),
        }
    )
    db.commit()
    db.refresh(event)
    await event_bus.publish(task.id, event)


def _ensure_not_cancelled(db: Session, task: BuildTask) -> None:
    db.refresh(task)
    if task.status == "cancelled":
        raise TaskCancelled()


def _build_options(task: BuildTask) -> Dict[str, bool]:
    raw = loads(task.build_options_json, {})
    aliases = {
        "extract_chapters": "chapter",
        "extract_knowledge_points": "extract",
        "extract_relations": "relation",
        "run_deduplication": "dedup",
        "run_validation": "quality",
    }
    normalized = {aliases.get(key, key): bool(value) for key, value in raw.items()}
    defaults = {"chapter": True, "extract": True, "relation": True, "dedup": True, "quality": True}
    defaults.update(normalized)
    return defaults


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


async def _llm_extract_kps(
    db: Session,
    chunks: List[DocumentChunk],
    course: Course,
    agent_config,
    model_config_id: Optional[int],
    requested_by: int,
    task_id: int,
    schema_mode: str = "strict",
    task: BuildTask = None,
) -> List[dict]:
    """Use LLM to extract knowledge points from document chunks."""
    resolved = resolve_config(db, "chat", model_config_id)
    client = OpenAICompatibleClient(resolved)

    batch_size = 5
    all_terms: List[dict] = []
    total_chunks = len(chunks)
    total_batches = (total_chunks + batch_size - 1) // batch_size
    last_emit_at = 0.0

    for batch_idx, i in enumerate(range(0, total_chunks, batch_size), start=1):
        batch = chunks[i:i + batch_size]
        content_lines = []
        for chunk in batch:
            chapter = chunk.chapter_title or "未知章节"
            content_lines.append("[chunk_id: {} | 章节: {}]\n{}".format(chunk.id, chapter, chunk.text[:900]))
        prompt_content = "\n---\n".join(content_lines)
        prompt = (agent_config.prompt_template
                  .replace("{{course}}", course.course_name)
                  .replace("{{content}}", prompt_content))

        messages = [
            {"role": "system", "content": agent_config.system_prompt or "你是一个课程知识图谱构建专家。"},
            {"role": "user", "content": prompt + (
                "\n\n请从以上课程资料中提取知识点，返回 JSON 数组，每个元素包含："
                "name（知识点名称）, chapter（所属章节）, definition（定义/描述）, "
                "source_chunk_id（证据所在chunk_id）, evidence_quote（必须逐字摘自该chunk的短引文）。"
                "只返回 JSON 数组，不要其他内容。格式："
                '[{"name":"知识点名","chapter":"章节名","definition":"定义描述",'
                '"source_chunk_id":1,"evidence_quote":"原文引文"}]'
            )},
        ]
        try:
            result = await client.complete(messages, db, requested_by, course.id, task_id, module_name="kp_extraction")
            text = result.content.strip()
            if text.startswith("```json"):
                text = text[7:]
            if text.startswith("```"):
                text = text[3:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()
            parsed = KP_LIST_ADAPTER.validate_python(loads(text, []))
            batch_by_id = {chunk.id: chunk for chunk in batch}
            for item in parsed:
                source = batch_by_id.get(item.source_chunk_id)
                if source is None or item.evidence_quote not in source.text:
                    continue
                all_terms.append(item.model_dump())
        except (ValidationError, ValueError, TypeError):
            pass
        except Exception as exc:
            if task is not None:
                await emit_event(
                    db, task, "llm_batch_error", "kp_extraction",
                    f"批次 {batch_idx}/{total_batches} 调用失败：{str(exc)[:120]}",
                    42, {"batch": batch_idx, "total_batches": total_batches},
                )
        finally:
            if task is not None:
                now = asyncio.get_event_loop().time()
                if now - last_emit_at >= 2.0 or batch_idx == total_batches:
                    pct = 42 + round((batch_idx / max(total_batches, 1)) * 13)
                    await emit_event(
                        db, task, "llm_batch_done", "kp_extraction",
                        f"LLM 已处理 {batch_idx}/{total_batches} 批（共 {total_chunks} 个 chunk）",
                        pct,
                        {"batch": batch_idx, "total_batches": total_batches, "total_chunks": total_chunks, "found": len(all_terms)},
                    )
                    last_emit_at = now

    return all_terms


async def _llm_analyze_relations(
    db: Session,
    kps: List[KnowledgePoint],
    course: Course,
    agent_config,
    model_config_id: Optional[int],
    requested_by: int,
    task_id: int,
    schema_mode: str = "strict",
) -> List[dict]:
    """Use LLM to determine semantic relationships between knowledge points."""
    if len(kps) < 2:
        return []
    resolved = resolve_config(db, "chat", model_config_id)
    client = OpenAICompatibleClient(resolved)

    kp_list = [{"code": kp.kp_code, "name": kp.name, "definition": kp.definition or ""} for kp in kps]
    allowed_by_mode = {
        "strict": {"PREREQUISITE_OF", "SUB_CONCEPT_OF", "RELATED_TO"},
        "hybrid": {"PREREQUISITE_OF", "SUB_CONCEPT_OF", "RELATED_TO", "PART_OF", "EXAMPLE_OF"},
        "loose": {"PREREQUISITE_OF", "SUB_CONCEPT_OF", "RELATED_TO", "PART_OF", "EXAMPLE_OF", "DERIVED_FROM"},
    }
    valid_types = allowed_by_mode.get(schema_mode, allowed_by_mode["strict"])
    prompt = (
        "以下是课程\"{}\"中已提取的知识点列表：\n\n{}\n\n"
        "请分析它们之间的语义关系，输出 JSON 数组。每个元素包含："
        "source（源知识点code）, target（目标知识点code）, "
        "relation_type（{}）, "
        "description（关系描述）。"
        "只返回 JSON 数组，不要其他内容。"
    ).format(course.course_name, json.dumps(kp_list, ensure_ascii=False, indent=2), " | ".join(sorted(valid_types)))

    messages = [
        {"role": "system", "content": agent_config.system_prompt or "你是课程知识图谱构建专家。"},
        {"role": "user", "content": prompt},
    ]
    try:
        result = await client.complete(messages, db, requested_by, course.id, task_id, module_name="relation_analysis")
        text = result.content.strip()
        if text.startswith("```json"):
            text = text[7:]
        if text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()
        parsed = RELATION_LIST_ADAPTER.validate_python(loads(text, []))
        return [rel.model_dump() for rel in parsed if rel.relation_type in valid_types]
    except (ValidationError, ValueError, TypeError):
        pass
    return []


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
        options = _build_options(task)
        _ensure_not_cancelled(db, task)

        course = db.get(Course, task.course_id)
        _reset_partial_version(db, task)
        agent_config = agent_config_service.resolve_config(db, task.agent_config_id)
        agent_options = loads(agent_config.options_json, {})
        agent_marker = "agent:{}@{}".format(agent_config.code, agent_config.version)
        await emit_event(
            db,
            task,
            "agent_loaded",
            "init",
            "已加载智能体配置：{} {}".format(agent_config.name, agent_config.version),
            4,
            {"agent_config_id": agent_config.id, "agent_code": agent_config.code},
        )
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
        _ensure_not_cancelled(db, task)

        if task.embedding_config_id:
            await emit_event(db, task, "embedding_started", "embedding", "开始写入向量索引", 22)
            for document in documents:
                await document_service.index_document_chunks(
                    db,
                    document,
                    embedding_config_id=task.embedding_config_id,
                    user_id=task.requested_by,
                    task_id=task.id,
                    strict=True,
                )
            await emit_event(db, task, "embedding_done", "embedding", "向量索引已完成", 24, {"chunk_count": len(chunks)})

        await emit_event(db, task, "chapter_started", "chapter", "开始识别章节", 25)
        chapter_by_title: Dict[str, Chapter] = {}
        fallback_title = course.course_name
        chapter_chunks = chunks if options["chapter"] else []
        for idx, chunk in enumerate(chapter_chunks):
            _ensure_not_cancelled(db, task)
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
                    confidence=float(agent_options.get("chapter_confidence", 0.75)) if chunk.chapter_title else float(agent_options.get("fallback_chapter_confidence", 0.5)),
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
                        element_id=chunk.element_id,
                        quote=chunk.text[:180],
                        confidence=chapter.confidence,
                    )
                )
        db.commit()
        await emit_event(
            db,
            task,
            "chapter_done" if options["chapter"] else "chapter_skipped",
            "chapter",
            "章节候选已生成" if options["chapter"] else "已按构建选项跳过章节识别",
            35,
            {"chapter_count": len(chapter_by_title)},
        )

        await emit_event(db, task, "extraction_started", "kp_extraction", "开始抽取知识点", 40)
        kp_by_name: Dict[str, KnowledgePoint] = {}

        llm_terms = []
        if options["extract"] and task.model_config_id:
            try:
                await emit_event(db, task, "llm_extraction", "kp_extraction", "LLM 语义抽取进行中", 42)
                llm_terms = await _llm_extract_kps(
                    db, chunks, course, agent_config,
                    task.model_config_id, task.requested_by, task.id,
                    task.schema_mode, task=task,
                )
            except Exception as exc:
                await emit_event(db, task, "llm_extraction_fallback", "kp_extraction", "LLM 抽取失败，降级为正则抽取", 42)

        if llm_terms:
            for item in llm_terms:
                name = item.get("name", "").strip()
                chapter_title = item.get("chapter", "")
                definition = item.get("definition", "")
                if not name or len(name) < 2:
                    continue
                normalized = normalize_term(name)
                if normalized in kp_by_name:
                    continue
                source_chunk = next((chunk for chunk in chunks if chunk.id == item.get("source_chunk_id")), None)
                evidence_quote = item.get("evidence_quote", "")
                if source_chunk is None or not evidence_quote or evidence_quote not in source_chunk.text:
                    continue
                chapter = chapter_by_title.get(chapter_title) or chapter_by_title.get(fallback_title)
                if not chapter:
                    for ch in chapter_by_title.values():
                        if chapter_title and (chapter_title in ch.title or ch.title in chapter_title):
                            chapter = ch
                            break
                kp = KnowledgePoint(
                    kp_code=next_code(db, course, "KP"),
                    course_id=course.id,
                    version_id=version.id,
                    chapter_id=chapter.id if chapter else None,
                    name=name,
                    normalized_name=normalized,
                    aliases_json="[]",
                    definition=definition,
                    difficulty=3,
                    importance="medium",
                    confidence=float(agent_options.get("knowledge_point_confidence", 0.75)),
                    status="pending",
                    created_by_agent=agent_marker,
                )
                db.add(kp)
                db.flush()
                db.add(EvidenceLink(
                    course_id=course.id, version_id=version.id,
                    entity_type="knowledge_point", entity_id=kp.id,
                    document_id=source_chunk.document_id, chunk_id=source_chunk.id,
                    element_id=source_chunk.element_id,
                    quote=evidence_quote, confidence=0.8,
                ))
                kp_by_name[normalized] = kp
            db.commit()

        regex_fallback_count = 0
        extraction_chunks = chunks if options["extract"] else []
        total_extraction_chunks = len(extraction_chunks)
        regex_last_emit = asyncio.get_event_loop().time()
        for chunk_idx, chunk in enumerate(extraction_chunks, start=1):
            _ensure_not_cancelled(db, task)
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
                    confidence=float(agent_options.get("knowledge_point_confidence", 0.68)),
                    status="pending",
                    created_by_agent=agent_marker,
                )
                db.add(kp)
                db.flush()
                db.add(EvidenceLink(
                    course_id=course.id, version_id=version.id,
                    entity_type="knowledge_point", entity_id=kp.id,
                    document_id=chunk.document_id, chunk_id=chunk.id,
                    element_id=chunk.element_id,
                    quote=_quote_for(chunk.text, term), confidence=0.8,
                ))
                kp_by_name[normalized] = kp
                regex_fallback_count += 1
            now = asyncio.get_event_loop().time()
            if now - regex_last_emit >= 1.5 or chunk_idx == total_extraction_chunks:
                pct = 55 + round((chunk_idx / max(total_extraction_chunks, 1)) * 7)
                await emit_event(
                    db, task, "chunk_extracted", "kp_extraction",
                    f"正则抽取已扫 {chunk_idx}/{total_extraction_chunks} 个 chunk",
                    pct,
                    {"kp_count": len(kp_by_name), "chunk_index": chunk_idx, "total_chunks": total_extraction_chunks},
                )
                regex_last_emit = now
        db.commit()
        await emit_event(
            db,
            task,
            "extraction_done" if options["extract"] else "extraction_skipped",
            "kp_extraction",
            "知识点候选已生成" if options["extract"] else "已按构建选项跳过知识点抽取",
            62,
            {"kp_count": len(kp_by_name), "llm_extracted": len(llm_terms), "regex_fallback": regex_fallback_count},
        )

        duplicate_candidate_count = 0
        if options["dedup"]:
            await emit_event(db, task, "dedup_started", "dedup", "开始检测疑似重复知识点", 64)
            kp_values = list(kp_by_name.values())
            for index, left in enumerate(kp_values):
                for right in kp_values[index + 1:]:
                    if SequenceMatcher(None, left.normalized_name, right.normalized_name).ratio() >= 0.72:
                        duplicate_candidate_count += 1
        await emit_event(
            db,
            task,
            "dedup_done" if options["dedup"] else "dedup_skipped",
            "dedup",
            "重复候选检测完成" if options["dedup"] else "已按构建选项跳过去重检测",
            66,
            {"candidate_count": duplicate_candidate_count},
        )

        await emit_event(db, task, "relation_started", "relation", "开始构建知识关系", 68)
        relations = 0
        kps = list(kp_by_name.values())

        for kp in kps if options["relation"] else []:
            _ensure_not_cancelled(db, task)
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
                    confidence=float(agent_options.get("relation_confidence", 0.8)),
                    status="pending",
                    created_by_agent=agent_marker,
                )
                db.add(rel)
                relations += 1

        llm_relations = []
        if options["relation"] and task.model_config_id and len(kps) >= 2:
            try:
                await emit_event(db, task, "llm_relation_analysis", "relation", "LLM 语义关系分析进行中", 72)
                llm_relations = await _llm_analyze_relations(
                    db, kps, course, agent_config,
                    task.model_config_id, task.requested_by, task.id,
                )
            except Exception:
                pass

        if llm_relations:
            kp_by_code = {kp.kp_code: kp for kp in kps}
            for rel_item in llm_relations:
                source = kp_by_code.get(rel_item["source"])
                target = kp_by_code.get(rel_item["target"])
                if not source or not target:
                    continue
                exists = db.execute(
                    select(KnowledgeRelation).where(
                        KnowledgeRelation.version_id == version.id,
                        KnowledgeRelation.source_type == "knowledge_point",
                        KnowledgeRelation.source_id == source.id,
                        KnowledgeRelation.target_type == "knowledge_point",
                        KnowledgeRelation.target_id == target.id,
                        KnowledgeRelation.relation_type == rel_item["relation_type"],
                        KnowledgeRelation.is_deleted == False,
                    )
                ).first()
                if exists:
                    continue
                rel = KnowledgeRelation(
                    relation_code=next_code(db, course, "REL"),
                    course_id=course.id,
                    version_id=version.id,
                    source_type="knowledge_point",
                    source_id=source.id,
                    source_code=source.kp_code,
                    target_type="knowledge_point",
                    target_id=target.id,
                    target_code=target.kp_code,
                    relation_type=rel_item["relation_type"],
                    description=rel_item.get("description", "LLM 分析语义关系"),
                    confidence=float(agent_options.get("relation_confidence", 0.75)),
                    status="pending",
                    created_by_agent=agent_marker,
                )
                db.add(rel)
                db.flush()
                ev = db.execute(
                    select(EvidenceLink).where(
                        EvidenceLink.entity_type == "knowledge_point",
                        EvidenceLink.entity_id == source.id,
                    )
                ).scalar_one_or_none()
                if ev:
                    db.add(EvidenceLink(
                        course_id=course.id, version_id=version.id,
                        entity_type="relation", entity_id=rel.id,
                        document_id=ev.document_id, chunk_id=ev.chunk_id,
                        element_id=ev.element_id, asset_id=ev.asset_id,
                        quote=ev.quote, confidence=0.7,
                    ))
                relations += 1
        elif options["relation"]:
            for left, right in zip(kps, kps[1:]):
                rel_type = "PREREQUISITE_OF"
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
                    description="基于文档顺序生成的前驱候选关系，需教师审核",
                    confidence=float(agent_options.get("sequence_relation_confidence", 0.55)),
                    status="pending",
                    created_by_agent=agent_marker,
                )
                db.add(rel)
                db.flush()
                ev = db.execute(
                    select(EvidenceLink).where(
                        EvidenceLink.entity_type == "knowledge_point",
                        EvidenceLink.entity_id == left.id,
                    )
                ).scalar_one_or_none()
                if ev:
                    db.add(EvidenceLink(
                        course_id=course.id, version_id=version.id,
                        entity_type="relation", entity_id=rel.id,
                        document_id=ev.document_id, chunk_id=ev.chunk_id,
                        element_id=ev.element_id, asset_id=ev.asset_id,
                        quote=ev.quote, confidence=0.65,
                    ))
                relations += 1
        db.commit()
        await emit_event(
            db,
            task,
            "relation_done" if options["relation"] else "relation_skipped",
            "relation",
            "关系候选已生成" if options["relation"] else "已按构建选项跳过关系构建",
            78,
            {"relation_count": relations, "llm_analyzed": len(llm_relations)},
        )
        _ensure_not_cancelled(db, task)

        await emit_event(db, task, "validation_started", "validation", "开始质量检测", 85)
        report = None
        if options["quality"]:
            report = validate_graph(db, course.id, version.id, float(agent_options.get("low_confidence_threshold", 0.6)))
            version.quality_score = report.score
            version.summary_json = report.summary_json
        version.status = "waiting_review"
        task.status = "waiting_review"
        task.finished_at = datetime.utcnow()
        db.commit()
        await emit_event(
            db,
            task,
            "validation_done" if report else "validation_skipped",
            "validation",
            "质量检测完成" if report else "已按构建选项跳过质量检测",
            94,
            {"score": report.score if report else None},
        )
        await emit_event(db, task, "review_ready", "review", "图谱候选结果已生成，等待教师审核", 100, {"version_id": version.id})
    except TaskCancelled:
        task = db.get(BuildTask, task_id)
        if task:
            task.status = "cancelled"
            task.finished_at = datetime.utcnow()
            db.commit()
            await emit_event(db, task, "task_cancelled", task.current_stage or "cancel", "任务已取消", task.progress)
    except asyncio.CancelledError:
        task = db.get(BuildTask, task_id)
        if task:
            task.status = "cancelled"
            task.finished_at = datetime.utcnow()
            db.commit()
            await emit_event(db, task, "task_cancelled", task.current_stage or "cancel", "任务已取消", task.progress)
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


def validate_graph(db: Session, course_id: int, version_id: int, low_confidence_threshold: float = 0.6) -> QualityReport:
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
        if kp.confidence < low_confidence_threshold:
            issues.append(("low_confidence_kp", "low", "知识点 {} 置信度较低".format(kp.kp_code), "knowledge_point", kp.id))
    for name, duplicates in by_name.items():
        if len(duplicates) > 1:
            issues.append(("duplicate_knowledge_point", "medium", "知识点 {} 存在重复候选".format(name), "knowledge_point", duplicates[0].id))
    for index, left in enumerate(kps):
        for right in kps[index + 1:]:
            if left.normalized_name == right.normalized_name:
                continue
            similarity = SequenceMatcher(None, left.normalized_name, right.normalized_name).ratio()
            if similarity >= 0.72:
                issues.append(
                    (
                        "duplicate_knowledge_point",
                        "medium",
                        "知识点 {} 与 {} 疑似重复（{:.0%}）".format(left.name, right.name, similarity),
                        "knowledge_point",
                        left.id,
                    )
                )

    kp_rel_ids = set()
    graph: Dict[int, List[int]] = {}
    for rel in relations:
        if rel.source_type == "knowledge_point" and rel.target_type == "knowledge_point":
            kp_rel_ids.add(rel.source_id)
        if rel.source_type == "knowledge_point" and rel.target_type == "knowledge_point":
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

    if not kps:
        score = 0
    else:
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
