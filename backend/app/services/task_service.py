import asyncio
import json
import re
from difflib import SequenceMatcher
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session
from pydantic import BaseModel, TypeAdapter, ValidationError

from app.core.config import settings
from app.db.models import (
    BuildTask,
    Chapter,
    Course,
    Document,
    DocumentChunk,
    DuplicatePairReview,
    EvidenceLink,
    GraphVersion,
    KnowledgePoint,
    KnowledgeRelation,
    LLMConfig,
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


def _auto_approve_high_confidence(
    db: Session,
    task: BuildTask,
    entity_type: str,
    threshold: float,
) -> int:
    """把 confidence >= threshold 的实体状态从 pending 改为 approved，返回处理条数。"""
    if threshold <= 0:
        return 0
    from app.db.models import KnowledgePoint, KnowledgeRelation
    target_cls = KnowledgePoint if entity_type == "knowledge_point" else KnowledgeRelation
    rows = db.execute(
        select(target_cls).where(
            target_cls.is_deleted == False,
            target_cls.status == "pending",
            target_cls.confidence >= threshold,
        )
    ).scalars().all()
    count = 0
    for row in rows:
        row.status = "approved"
        count += 1
    if count:
        db.commit()
    return count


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
    # 把自动审批阈值也写进 build_options（前端可能放在 build_options 里，也可能放在顶层 auto_approve_threshold）
    opts = dict(payload.build_options)
    opts.setdefault("auto_approve_threshold", payload.auto_approve_threshold)
    task = BuildTask(
        task_code=next_code(db, course, "TASK"),
        course_id=payload.course_id,
        requested_by=user.id,
        document_ids_json=dumps(payload.document_ids),
        model_config_id=payload.model_config_id,
        embedding_config_id=payload.embedding_config_id,
        agent_config_id=agent_config.id,
        schema_mode=payload.schema_mode,
        build_options_json=dumps(opts),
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
    defaults = {"chapter": True, "extract": True, "relation": True, "dedup": True, "dedup_llm": False, "quality": True}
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
    auto_approve_threshold: float = 0.85,
) -> List[dict]:
    """Use LLM to extract knowledge points from document chunks."""
    resolved = resolve_config(db, "chat", model_config_id)
    client = OpenAICompatibleClient(resolved)

    # 一次送 20 个 chunk 给 LLM（百炼 Embedding/Chat 单批上限），减少总批数
    batch_size = 20
    # Flash 模型主要耗时在服务端推理，允许通过环境变量拉高并发。
    concurrency = settings.llm_extraction_concurrency
    semaphore = asyncio.Semaphore(concurrency)
    # 阈值转字符串用于 prompt（避免 0.85 显示成 0.8500000001）
    threshold_str = f"{auto_approve_threshold:.2f}".rstrip("0").rstrip(".")

    all_terms: List[dict] = []
    total_chunks = len(chunks)
    total_batches = (total_chunks + batch_size - 1) // batch_size
    completed = 0

    async def process_one(batch_idx: int, batch: List[DocumentChunk]) -> List[dict]:
        """单次 LLM 调用，结果立即入库后返回。"""
        async with semaphore:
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
                    f"\n\n请从以上课程资料中提取知识点，返回 JSON 数组，每个元素包含："
                    "name（知识点名称）, chapter（所属章节）, definition（定义/描述）, "
                    "source_chunk_id（证据所在chunk_id）, evidence_quote（必须逐字摘自该chunk的短引文）, "
                    "confidence（你对该知识点的把握度，0~1 之间的小数）。\n"
                    f"重要：教师会自动审批 confidence ≥ {threshold_str} 的知识点；"
                    f"confidence < {threshold_str} 的会要求人工复核。\n"
                    "请客观评估 confidence：定义清晰、原文有明确支撑的给 0.85+；"
                    "定义模糊、推断成分多的给 0.5-0.7；纯靠猜测的给 0.3 以下。\n"
                    "只返回 JSON 数组，不要其他内容。格式："
                    '[{"name":"知识点名","chapter":"章节名","definition":"定义描述",'
                    '"source_chunk_id":1,"evidence_quote":"原文引文","confidence":0.85}]'
                )},
            ]
            try:
                result = await client.complete(
                    messages, db, requested_by, course.id, task_id,
                    module_name="kp_extraction",
                )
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
                terms: List[dict] = []
                for item in parsed:
                    source = batch_by_id.get(item.source_chunk_id)
                    if source is None or item.evidence_quote not in source.text:
                        continue
                    terms.append(item.model_dump())
                return terms, None
            except Exception as exc:
                return [], str(exc)[:200]

    # 提交所有批次
    tasks = [
        asyncio.create_task(process_one(idx, chunks[i:i + batch_size]))
        for idx, i in enumerate(range(0, total_chunks, batch_size), start=1)
    ]

    # 按完成顺序处理结果（边完成边入库 + emit）
    for future in asyncio.as_completed(tasks):
        terms, err = await future
        completed += 1
        if terms:
            all_terms.extend(terms)
        if err and task is not None:
            # 找出对应 batch_idx（task 的 name 记录不到，简化为使用 completed）
            await emit_event(
                db, task, "llm_batch_error", "kp_extraction",
                f"LLM 批次调用失败：{err}",
                42, {"completed": completed, "total_batches": total_batches},
            )
        if task is not None:
            pct = 42 + round((completed / max(total_batches, 1)) * 13)
            await emit_event(
                db, task, "llm_batch_done", "kp_extraction",
                f"LLM 已完成 {completed}/{total_batches} 批（{len(all_terms)} 个知识点）",
                pct,
                {
                    "completed": completed,
                    "total_batches": total_batches,
                    "total_chunks": total_chunks,
                    "found": len(all_terms),
                },
            )
        _ensure_not_cancelled(db, task)

    return all_terms


async def _llm_verify_terms(
    db: Session,
    terms: List[dict],
    chunks: List[DocumentChunk],
    course: Course,
    model_config_id: Optional[int],
    requested_by: int,
    task_id: int,
    task: BuildTask = None,
    chapter_text_by_id: Optional[Dict[int, str]] = None,
) -> Dict[int, dict]:
    """2 次评估：批量 LLM 校验（每批 8 条 KP，可配置并发）。
    如果传了 chapter_text_by_id，则使用章节全文作为上下文（第二次校验）。
    返回 {原始 term 序号: {keep: bool, confidence: float, reason: str}}"""
    if not terms:
        return {}
    resolved = resolve_config(db, "chat", model_config_id)
    client = OpenAICompatibleClient(resolved)
    semaphore = asyncio.Semaphore(settings.llm_verify_concurrency)
    chunk_by_id = {c.id: c for c in chunks}
    batch_size = 8  # 章节模式上下文更长，缩小批次

    async def verify_batch(indices: List[int], batch: List[dict]) -> Dict[int, dict]:
        async with semaphore:
            batch_items = []
            for i, term in zip(indices, batch):
                kw = term.get("name", "").strip()
                definition = term.get("definition", "")
                quote = term.get("evidence_quote", "")
                source_text = term.get("source_text", "")
                if not source_text:
                    source_id = term.get("source_chunk_id")
                    if source_id and source_id in chunk_by_id:
                        source_text = chunk_by_id[source_id].text
                chapter_text = ""
                if chapter_text_by_id:
                    chapter_id = term.get("chapter_id")
                    if chapter_id and chapter_id in chapter_text_by_id:
                        chapter_text = chapter_text_by_id[chapter_id]
                batch_items.append({
                    "idx": i,
                    "name": kw,
                    "definition": definition,
                    "evidence_quote": quote,
                    "source_text": source_text,
                    "chapter_text": chapter_text,
                })
            if chapter_text_by_id:
                # Pass 2 prompt: 章节全文 + 上下文
                prompt_items = "\n\n".join(
                    f"--- 候选 #{item['idx']} ---\n"
                    f"候选名：{item['name']}\n"
                    f"定义：{item['definition']}\n"
                    f"原文证据：{item['evidence_quote']}\n"
                    f"所在章节全文：{item['chapter_text'][:3500]}"
                    for item in batch_items
                )
                system_msg = "你是课程知识图谱质量审核员。教学概念往往分散在章节多个段落中，需要在整章范围内寻找支撑。"
                judge_criteria = (
                    "判断标准：\n"
                    "- 候选概念在章节全文中有清晰定义或直接支撑 → keep=true, confidence=0.85+\n"
                    "- 概念在章节中有相关论述，定义与原文一致或合理概括 → keep=true, confidence=0.7\n"
                    "- 概念是章节内容的概括/标题/抽象，定义与章节主旨相符 → keep=true, confidence=0.7\n"
                    "- 概念在章节中只有弱关联，定义需要较多推断 → keep=true, confidence=0.5\n"
                    "- 候选名/定义与章节无关，是LLM幻觉 → keep=false, confidence=0.1"
                )
            else:
                # Pass 1 prompt: 单 chunk 上下文
                prompt_items = "\n\n".join(
                    f"--- 候选 #{item['idx']} ---\n"
                    f"候选名：{item['name']}\n"
                    f"定义：{item['definition']}\n"
                    f"原文证据：{item['evidence_quote']}\n"
                    f"完整原文：{item['source_text'][:2000]}"
                    for item in batch_items
                )
                system_msg = "你是一个课程知识图谱质量审核员，请逐条评估候选知识点的可信度。"
                judge_criteria = (
                    "判断标准：\n"
                    "- 若候选名在原文中能直接找到，且定义有合理依据 → keep=true, confidence=0.9\n"
                    "- 若定义基本正确但表述有偏差 → keep=true, confidence=0.7\n"
                    "- 若候选名仅在原文中间接相关，定义是过度推断 → keep=true, confidence=0.5\n"
                    "- 若候选名/定义与原文无关，是LLM幻觉 → keep=false, confidence=0.1"
                )
            messages = [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": (
                    f"请评估以下 {len(batch_items)} 个候选知识点的可信度。\n\n"
                    f"{prompt_items}\n\n"
                    f"{judge_criteria}\n\n"
                    "只返回 JSON 数组，与输入的候选顺序一致：\n"
                    '[{"keep": true/false, "confidence": 0.0~1.0, "reason": "一句话"}, ...]'
                )},
            ]
            try:
                r = await client.complete(
                    messages, db, requested_by, course.id, task_id,
                    module_name="kp_verify",
                )
                text = r.content.strip()
                if text.startswith("```json"): text = text[7:]
                if text.startswith("```"): text = text[3:]
                if text.endswith("```"): text = text[:-3]
                text = text.strip()
                parsed = loads(text, [])
                result = {}
                for i, item in enumerate(batch_items):
                    if i < len(parsed) and isinstance(parsed[i], dict):
                        d = parsed[i]
                        result[item["idx"]] = {
                            "keep": bool(d.get("keep", True)),
                            "confidence": max(0.0, min(1.0, float(d.get("confidence", 0.5)))),
                            "reason": str(d.get("reason", ""))[:200],
                        }
                    else:
                        result[item["idx"]] = {"keep": True, "confidence": 0.5, "reason": "parse failed"}
                return result
            except Exception:
                return {item["idx"]: {"keep": True, "confidence": 0.5, "reason": "verify failed"} for item in batch_items}

    batches = [terms[i:i + batch_size] for i in range(0, len(terms), batch_size)]
    indices = [list(range(i, min(i + batch_size, len(terms)))) for i in range(0, len(terms), batch_size)]
    batch_tasks = [asyncio.create_task(verify_batch(iv, b)) for iv, b in zip(indices, batches)]
    results: Dict[int, dict] = {}
    done = 0
    total = len(terms)
    for fut in asyncio.as_completed(batch_tasks):
        partial = await fut
        results.update(partial)
        done += len(partial)
        if task is not None:
            label = "二次评估(章节)" if chapter_text_by_id else "二次评估"
            await emit_event(
                db, task, "verify_progress", "kp_extraction",
                f"{label}已校准 {done}/{total} 条",
                52 if chapter_text_by_id else 50, {"done": done, "total": total},
            )
    return results


async def _llm_dedupe_kps(
    db: Session,
    kps: List[KnowledgePoint],
    course: Course,
    model_config_id: Optional[int],
    requested_by: int,
    task_id: int,
    task: BuildTask = None,
    batch_size: int = 12,
) -> List[Dict[str, Any]]:
    """让 LLM 在每个 batch 内找出语义重复的 KP 对。
    返回 merge 列表：[{"keep_id": int, "remove_id": int, "reason": str, "score": float}, ...]
    同一对只保留一条（取 score 最高或 keep_id 较小者优先）。"""
    if not kps or len(kps) < 2:
        return []
    resolved = resolve_config(db, "chat", model_config_id)
    client = OpenAICompatibleClient(resolved)
    semaphore = asyncio.Semaphore(settings.llm_dedup_concurrency)

    async def dedup_batch(batch: List[KnowledgePoint]) -> List[Dict[str, Any]]:
        async with semaphore:
            items_text = "\n".join(
                f"[{kp.id}] {kp.name}: {(kp.definition or '')[:120]}"
                for kp in batch
            )
            messages = [
                {"role": "system", "content": "课程知识图谱去重专家。只输出 JSON 数组。"},
                {"role": "user", "content": (
                    f"从下列 {len(batch)} 个 KP 中找出语义重复对（同一概念不同表述）。\n"
                    f"{items_text}\n\n"
                    "只输出 JSON 数组如 [{\"keep_id\":a,\"remove_id\":b,\"reason\":\"c\"}]，无重复则 []。\n"
                    "上位/下位概念、并列概念不重复。"
                )},
            ]
            try:
                r = await client.complete(
                    messages, db, requested_by, course.id, task_id,
                    module_name="kp_dedup",
                )
                text = (r.content or "").strip()
                if text.startswith("```json"): text = text[7:]
                if text.startswith("```"): text = text[3:]
                if text.endswith("```"): text = text[:-3]
                text = text.strip()
                parsed = loads(text, [])
                valid_ids = {kp.id for kp in batch}
                results = []
                for item in parsed:
                    if not isinstance(item, dict):
                        continue
                    keep_id = item.get("keep_id")
                    remove_id = item.get("remove_id")
                    if keep_id in valid_ids and remove_id in valid_ids and keep_id != remove_id:
                        results.append({
                            "keep_id": int(keep_id),
                            "remove_id": int(remove_id),
                            "score": float(item.get("score", 0.8)),
                            "reason": str(item.get("reason", ""))[:200],
                        })
                return results
            except Exception:
                return []

    batches = [kps[i:i + batch_size] for i in range(0, len(kps), batch_size)]
    tasks_b = [asyncio.create_task(dedup_batch(b)) for b in batches]
    all_merges: List[Dict[str, Any]] = []
    for fut in asyncio.as_completed(tasks_b):
        partial = await fut
        all_merges.extend(partial)
        if task is not None:
            await emit_event(
                db, task, "dedup_llm_progress", "kp_extraction",
                f"语义去重已扫 {len(all_merges) // max(len(batches), 1) * len(batches)}/{len(kps)} 个候选",
                60, {"merges_found": len(all_merges), "total": len(kps)},
            )

    # 去重：同一对只保留一个，按 keep_id 小优先
    seen = set()
    deduped = []
    for m in sorted(all_merges, key=lambda x: (x["keep_id"], -x["score"])):
        key = (min(m["keep_id"], m["remove_id"]), max(m["keep_id"], m["remove_id"]))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(m)
    return deduped


def _apply_kp_merge(
    db: Session,
    keep: KnowledgePoint,
    remove: KnowledgePoint,
    reason: str = "",
    commit: bool = True,
) -> Dict[str, Any]:
    """把 remove KP 合并到 keep KP：转移关系、转移证据、标记 remove 为 merged。"""
    transferred_rels = 0
    # Preserve earlier batched merges before refreshing the identity map.
    # Calling expire_all() with pending changes would silently discard them.
    db.flush()
    db.expire_all()
    # 转移 remove 的关系：指向 remove 的，改为指向 keep（去重）
    rels_with_remove = db.execute(
        select(KnowledgeRelation).where(
            KnowledgeRelation.version_id == keep.version_id,
            KnowledgeRelation.is_deleted == False,
            or_(
                KnowledgeRelation.source_id == remove.id,
                KnowledgeRelation.target_id == remove.id,
            ),
        )
    ).scalars().all()
    for rel in rels_with_remove:
        rel_id = rel.id
        if (
            rel.source_type == "knowledge_point"
            and rel.target_type == "knowledge_point"
            and {rel.source_id, rel.target_id} == {keep.id, remove.id}
        ):
            rel.is_deleted = True
            continue
        if rel.source_id == remove.id:
            # 看看 keep 是不是已经有相同关系（不包含自己）
            dup = db.execute(
                select(KnowledgeRelation).where(
                    KnowledgeRelation.version_id == keep.version_id,
                    KnowledgeRelation.id != rel_id,
                    KnowledgeRelation.source_type == rel.source_type,
                    KnowledgeRelation.source_id == keep.id,
                    KnowledgeRelation.target_type == rel.target_type,
                    KnowledgeRelation.target_id == rel.target_id,
                    KnowledgeRelation.relation_type == rel.relation_type,
                    KnowledgeRelation.is_deleted == False,
                )
            ).scalars().first()
            if dup:
                rel.is_deleted = True
                continue
            rel.source_id = keep.id
            if rel.source_type == "knowledge_point":
                rel.source_code = keep.kp_code
            transferred_rels += 1
        elif rel.target_id == remove.id:
            dup = db.execute(
                select(KnowledgeRelation).where(
                    KnowledgeRelation.version_id == keep.version_id,
                    KnowledgeRelation.id != rel_id,
                    KnowledgeRelation.source_type == rel.source_type,
                    KnowledgeRelation.source_id == rel.source_id,
                    KnowledgeRelation.target_type == rel.target_type,
                    KnowledgeRelation.target_id == keep.id,
                    KnowledgeRelation.relation_type == rel.relation_type,
                    KnowledgeRelation.is_deleted == False,
                )
            ).scalars().first()
            if dup:
                rel.is_deleted = True
                continue
            rel.target_id = keep.id
            if rel.target_type == "knowledge_point":
                rel.target_code = keep.kp_code
            transferred_rels += 1

    # 转移证据：把 remove 的 evidence 关联到 keep（如无重复）
    evidence_links = db.execute(
        select(EvidenceLink).where(
            EvidenceLink.entity_type == "knowledge_point",
            EvidenceLink.entity_id == remove.id,
            EvidenceLink.version_id == keep.version_id,
        )
    ).scalars().all()
    for ev in evidence_links:
        existing = db.execute(
            select(EvidenceLink).where(
                EvidenceLink.entity_type == "knowledge_point",
                EvidenceLink.entity_id == keep.id,
                EvidenceLink.document_id == ev.document_id,
                EvidenceLink.chunk_id == ev.chunk_id,
                EvidenceLink.version_id == keep.version_id,
            )
        ).scalars().first()
        if existing:
            # EvidenceLink 没有 is_deleted 列，直接删除重复的
            db.delete(ev)
        else:
            ev.entity_id = keep.id

    # 标记 remove 为 merged
    remove.status = "merged"
    remove.aliases_json = json.dumps(
        list({remove.name, *json.loads(remove.aliases_json or "[]")}),
        ensure_ascii=False,
    )
    # 把 remove 的名字加进 keep 的别名
    keep_aliases = json.loads(keep.aliases_json or "[]")
    if remove.name and remove.name != keep.name and remove.name not in keep_aliases:
        keep_aliases.append(remove.name)
    keep.aliases_json = json.dumps(keep_aliases, ensure_ascii=False)

    # 取较高的 confidence / 合并定义
    if (remove.confidence or 0) > (keep.confidence or 0):
        keep.confidence = remove.confidence
    if remove.definition and len(remove.definition) > len(keep.definition or ""):
        keep.definition = remove.definition

    if commit:
        db.commit()
    return {"transferred_rels": transferred_rels, "ev_transferred": len(evidence_links)}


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
        # 自动审批阈值：从 build_options 读，缺省 0.85
        try:
            _raw = loads(task.build_options_json, {})
        except Exception:
            _raw = {}
        auto_approve_threshold = float(_raw.get("auto_approve_threshold", 0.85) or 0.85)
        if auto_approve_threshold < 0 or auto_approve_threshold > 1:
            auto_approve_threshold = 0.85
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
        # 新 build 启动时，把此 course 的旧 draft 版本标记为 superseded，避免它们污染默认查询
        archived = db.execute(
            select(GraphVersion).where(
                GraphVersion.course_id == course.id,
                GraphVersion.id != version.id,
                GraphVersion.status == "draft",
            )
        ).scalars().all()
        for old_v in archived:
            old_v.status = "superseded"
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
        # 章节自动审批：高置信度（≥ 阈值）直接 approved，低置信度保持 pending 等教师确认
        chapter_auto = 0
        if options["chapter"] and len(chapter_by_title) > 0:
            for ch in chapter_by_title.values():
                if ch.confidence >= auto_approve_threshold:
                    ch.status = "approved"
                    chapter_auto += 1
            db.commit()
            if chapter_auto:
                await emit_event(
                    db, task, "chapters_auto_approved", "chapter",
                    f"按阈值 ≥ {auto_approve_threshold:.2f} 自动通过 {chapter_auto} 个高置信度章节",
                    33,
                    {"auto_approved": chapter_auto, "pending": len(chapter_by_title) - chapter_auto},
                )
        await emit_event(
            db,
            task,
            "chapter_done" if options["chapter"] else "chapter_skipped",
            "chapter",
            "章节候选已生成" if options["chapter"] else "已按构建选项跳过章节识别",
            35,
            {"chapter_count": len(chapter_by_title), "auto_approved": chapter_auto},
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
                    auto_approve_threshold=auto_approve_threshold,
                )
            except Exception as exc:
                await emit_event(db, task, "llm_extraction_fallback", "kp_extraction", "LLM 抽取失败，降级为正则抽取", 42)

        if llm_terms:
            default_kp_conf = float(agent_options.get("knowledge_point_confidence", 0.75))
            # 收集"低置信度需二次评估"的候选：raw_conf 介于 0.3 和阈值之间
            borderline: list = []  # [(kp, term_dict, raw_conf)]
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
                # LLM 返回的 confidence：clamp 到 0~1，缺省/非法则用 agent_options 默认值
                raw_conf = item.get("confidence")
                try:
                    conf_val = float(raw_conf)
                except (TypeError, ValueError):
                    conf_val = default_kp_conf
                conf_val = max(0.0, min(1.0, conf_val))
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
                    confidence=conf_val,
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
        # 抽取完成后，按 admin 设定的阈值自动审批高置信度 KP
        if options["extract"] and len(kp_by_name) > 0:
            auto_count = _auto_approve_high_confidence(db, task, "knowledge_point", auto_approve_threshold)
            if auto_count:
                await emit_event(
                    db, task, "kps_auto_approved", "kp_extraction",
                    f"按阈值 ≥ {auto_approve_threshold:.2f} 自动通过 {auto_count} 个高置信度知识点",
                    62,
                    {"auto_approved": auto_count, "threshold": auto_approve_threshold, "pending": len(kp_by_name) - auto_count},
                )

        # 对所有仍 pending 的 KP 做 LLM 二次评估（含全文上下文）
        has_chat_model = bool(
            task.model_config_id
            or settings.qwen_api_key
            or db.execute(
                select(LLMConfig.id).where(
                    LLMConfig.capability == "chat",
                    LLMConfig.is_active == True,
                ).limit(1)
            ).scalar_one_or_none()
        )
        if options["extract"] and auto_approve_threshold > 0 and has_chat_model:
            pending_kps = db.execute(
                select(KnowledgePoint).where(
                    KnowledgePoint.version_id == version.id,
                    KnowledgePoint.is_deleted == False,
                    KnowledgePoint.status == "pending",
                    KnowledgePoint.confidence < auto_approve_threshold,
                )
            ).scalars().all()
            if pending_kps:
                # 收集每个 pending KP 的 evidence chunk 上下文
                kp_ids = [kp.id for kp in pending_kps]
                evidence_links = db.execute(
                    select(EvidenceLink).where(
                        EvidenceLink.entity_type == "knowledge_point",
                        EvidenceLink.entity_id.in_(kp_ids),
                        EvidenceLink.version_id == version.id,
                    )
                ).scalars().all()
                chunk_ids = set(
                    el.chunk_id for el in evidence_links if el.chunk_id
                )
                chunk_map = {c.id: c for c in chunks} if chunks else {}
                # 有缺失的 chunk 从 DB 补齐
                missing_ids = chunk_ids - set(chunk_map.keys())
                if missing_ids:
                    extra_chunks = db.execute(
                        select(DocumentChunk).where(DocumentChunk.id.in_(missing_ids))
                    ).scalars().all()
                    for c in extra_chunks:
                        chunk_map[c.id] = c
                ev_link_by_kp = {el.entity_id: el for el in evidence_links}
                # 构建 verify payload：只用有 chunk 上下文的 pending KP
                verify_payload = []
                kp_index_map = {}
                for kp in pending_kps:
                    el = ev_link_by_kp.get(kp.id)
                    source_id = el.chunk_id if el else None
                    source_chunk = chunk_map.get(source_id)
                    source_text = source_chunk.text if source_chunk else kp.definition or ""
                    verify_payload.append({
                        "name": kp.name,
                        "definition": kp.definition or "",
                        "evidence_quote": el.quote if el else "",
                        "source_chunk_id": source_id,
                        "source_text": source_text,
                        "chapter_id": kp.chapter_id,
                    })
                    kp_index_map[len(verify_payload) - 1] = kp
                if len(verify_payload) > 0:
                    # Pass 1: 单 chunk 上下文
                    await emit_event(
                        db, task, "verify_started", "kp_extraction",
                        f"开始二次评估 {len(verify_payload)} 条中等置信度候选",
                        50 + round(7 * (1 - len(verify_payload) / max(len(kp_by_name), 1))),
                        {"count": len(verify_payload)},
                    )
                    verify_results = await _llm_verify_terms(
                        db, verify_payload, chunks, course,
                        task.model_config_id, task.requested_by, task.id, task=task,
                    )
                    discarded = 0
                    bumped = 0
                    still_pending_indices = []
                    for idx, kp in kp_index_map.items():
                        r = verify_results.get(idx, {"keep": True, "confidence": kp.confidence, "reason": ""})
                        if not r["keep"]:
                            db.delete(kp)
                            kp_by_name.pop(kp.normalized_name, None)
                            discarded += 1
                        else:
                            kp.confidence = r["confidence"]
                            if r["confidence"] >= auto_approve_threshold:
                                kp.status = "approved"
                                bumped += 1
                            else:
                                still_pending_indices.append(idx)
                    if discarded or bumped:
                        db.commit()
                        await emit_event(
                            db, task, "verify_done", "kp_extraction",
                            f"二次评估完成：丢弃 {discarded} 条幻觉，确认 {bumped} 条升级到 ≥{auto_approve_threshold:.2f}",
                            55, {"discarded": discarded, "bumped": bumped, "total": len(verify_payload)},
                        )

                    # Pass 2: 对仍 pending 的 KP，加载完整章节上下文再评估
                    if still_pending_indices and options["extract"]:
                        # 按 chapter_title 聚合所有 chunks 作为章节全文
                        title_to_chunks: Dict[str, List[DocumentChunk]] = {}
                        all_chunks = chunks if chunks else db.execute(
                            select(DocumentChunk).where(
                                DocumentChunk.course_id == course.id
                            )
                        ).scalars().all()
                        for c in all_chunks:
                            title = c.chapter_title or ""
                            title_to_chunks.setdefault(title, []).append(c)
                        chapter_text_by_title: Dict[str, str] = {
                            t: "\n".join(cc.text for cc in ccs if cc.text)
                            for t, ccs in title_to_chunks.items()
                            if t
                        }
                        chapter_id_to_title: Dict[int, str] = {}
                        chapter_titles_in_db = db.execute(
                            select(Chapter).where(
                                Chapter.version_id == version.id
                            )
                        ).scalars().all()
                        for ch in chapter_titles_in_db:
                            chapter_id_to_title[ch.id] = ch.title
                        chapter_text_by_id: Dict[int, str] = {}
                        for cid in [verify_payload[i].get("chapter_id") for i in still_pending_indices]:
                            if cid and cid not in chapter_text_by_id:
                                title = chapter_id_to_title.get(cid)
                                if title and title in chapter_text_by_title:
                                    chapter_text_by_id[cid] = chapter_text_by_title[title]
                        pass2_payload = [verify_payload[i] for i in still_pending_indices]
                        pass2_index_map = {new_i: kp_index_map[old_i] for new_i, old_i in enumerate(still_pending_indices)}
                        if pass2_payload:
                            await emit_event(
                                db, task, "verify_started", "kp_extraction",
                                f"开始三次评估（章节全文）{len(pass2_payload)} 条候选",
                                56,
                                {"count": len(pass2_payload)},
                            )
                            verify_results2 = await _llm_verify_terms(
                                db, pass2_payload, chunks, course,
                                task.model_config_id, task.requested_by, task.id,
                                task=task, chapter_text_by_id=chapter_text_by_id,
                            )
                            bumped2 = 0
                            discarded2 = 0
                            for idx, kp in pass2_index_map.items():
                                r = verify_results2.get(idx, {"keep": True, "confidence": kp.confidence, "reason": ""})
                                if not r["keep"]:
                                    db.delete(kp)
                                    kp_by_name.pop(kp.normalized_name, None)
                                    discarded2 += 1
                                else:
                                    kp.confidence = r["confidence"]
                                    if r["confidence"] >= auto_approve_threshold:
                                        kp.status = "approved"
                                        bumped2 += 1
                            if bumped2 or discarded2:
                                db.commit()
                                await emit_event(
                                    db, task, "verify_done", "kp_extraction",
                                    f"三次评估完成：丢弃 {discarded2} 条，又确认 {bumped2} 条升级到 ≥{auto_approve_threshold:.2f}",
                                    58, {"discarded": discarded2, "bumped": bumped2, "total": len(pass2_payload)},
                                )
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
        llm_merge_count = 0
        if options["dedup"]:
            await emit_event(db, task, "dedup_started", "dedup", "开始检测疑似重复知识点", 64)
            kp_values = list(kp_by_name.values())
            for index, left in enumerate(kp_values):
                for right in kp_values[index + 1:]:
                    if SequenceMatcher(None, left.normalized_name, right.normalized_name).ratio() >= 0.72:
                        duplicate_candidate_count += 1
            # LLM 语义去重：批量找重复并自动合并（默认关闭，太慢）
            if options.get("dedup_llm", False) and task.model_config_id and kp_values:
                await emit_event(
                    db, task, "dedup_llm_started", "dedup",
                    f"开始 LLM 语义去重（{len(kp_values)} 个候选）",
                    65,
                )
                llm_merges = await _llm_dedupe_kps(
                    db, kp_values, course,
                    task.model_config_id, task.requested_by, task.id,
                    task=task,
                )
                for m in llm_merges:
                    keep = db.get(KnowledgePoint, m["keep_id"])
                    remove = db.get(KnowledgePoint, m["remove_id"])
                    if not keep or not remove or keep.is_deleted or remove.is_deleted:
                        continue
                    if keep.version_id != remove.version_id:
                        continue
                    info = _apply_kp_merge(db, keep, remove, m.get("reason", ""))
                    llm_merge_count += 1
                    # 从 kp_by_name 移除被合并的
                    kp_by_name.pop(remove.normalized_name, None)
                    await emit_event(
                        db, task, "dedup_llm_merged", "dedup",
                        f"合并：'{remove.name}' → '{keep.name}'（{m.get('reason', '')})",
                        66,
                        {
                            "keep_id": keep.id,
                            "remove_id": remove.id,
                            "keep_name": keep.name,
                            "remove_name": remove.name,
                            "transferred_rels": info["transferred_rels"],
                            "reason": m.get("reason"),
                        },
                    )
        await emit_event(
            db,
            task,
            "dedup_done" if options["dedup"] else "dedup_skipped",
            "dedup",
            "重复候选检测完成" if options["dedup"] else "已按构建选项跳过去重检测",
            66,
            {
                "candidate_count": duplicate_candidate_count,
                "llm_merged": llm_merge_count,
            },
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
                ).scalars().first()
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
                ).scalars().first()
                if ev and ev.document_id and ev.chunk_id and ev.quote:
                    try:
                        db.add(EvidenceLink(
                            course_id=course.id, version_id=version.id,
                            entity_type="relation", entity_id=rel.id,
                            document_id=ev.document_id, chunk_id=ev.chunk_id,
                            element_id=ev.element_id, asset_id=ev.asset_id,
                            quote=ev.quote, confidence=0.7,
                        ))
                        db.flush()
                    except Exception:
                        db.rollback()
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
                ).scalars().first()
                if ev and ev.document_id and ev.chunk_id and ev.quote:
                    try:
                        db.add(EvidenceLink(
                            course_id=course.id, version_id=version.id,
                            entity_type="relation", entity_id=rel.id,
                            document_id=ev.document_id, chunk_id=ev.chunk_id,
                            element_id=ev.element_id, asset_id=ev.asset_id,
                            quote=ev.quote, confidence=0.65,
                        ))
                        db.flush()
                    except Exception:
                        db.rollback()
                relations += 1
        db.commit()
        # 关系构建完成后，按阈值自动审批高置信度关系
        if options["relation"] and relations > 0:
            auto_count = _auto_approve_high_confidence(db, task, "knowledge_relation", auto_approve_threshold)
            if auto_count:
                await emit_event(
                    db, task, "relations_auto_approved", "relation",
                    f"按阈值 ≥ {auto_approve_threshold:.2f} 自动通过 {auto_count} 条高置信度关系",
                    78,
                    {"auto_approved": auto_count, "threshold": auto_approve_threshold, "pending": relations - auto_count},
                )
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
        import traceback
        task = db.get(BuildTask, task_id)
        if task:
            task.status = "failed"
            task.failed_stage = task.current_stage or "unknown"
            tb = traceback.format_exc()
            task.error_message = f"{type(exc).__name__}: {exc}\n{tb}"[:2000]
            task.finished_at = datetime.utcnow()
            db.commit()
            await emit_event(db, task, "task_failed", task.failed_stage, str(exc)[:200], task.progress)
    finally:
        db.close()


def _pair_key(left_id: int, right_id: int) -> Tuple[int, int]:
    return (left_id, right_id) if left_id < right_id else (right_id, left_id)


def _reviewed_distinct_pairs(db: Session, version_id: int) -> Set[Tuple[int, int]]:
    rows = db.execute(
        select(DuplicatePairReview).where(
            DuplicatePairReview.version_id == version_id,
            DuplicatePairReview.decision == "distinct",
        )
    ).scalars().all()
    return {_pair_key(row.left_kp_id, row.right_kp_id) for row in rows}


def _duplicate_candidates(
    kps: List[KnowledgePoint],
    ignored_pairs: Optional[Set[Tuple[int, int]]] = None,
) -> List[Tuple[KnowledgePoint, KnowledgePoint, float, float, str]]:
    """Return plausible duplicate pairs while preserving semantic review results."""
    ignored = ignored_pairs or set()
    candidates: List[Tuple[KnowledgePoint, KnowledgePoint, float, float, str]] = []
    for index, left in enumerate(kps):
        for right in kps[index + 1:]:
            if _pair_key(left.id, right.id) in ignored:
                continue
            if left.normalized_name == right.normalized_name:
                candidates.append((left, right, 1.0, 1.0, "medium"))
                continue
            name_similarity = SequenceMatcher(
                None,
                left.normalized_name,
                right.normalized_name,
            ).ratio()
            if name_similarity < 0.72:
                continue
            left_definition = (left.definition or "").strip()
            right_definition = (right.definition or "").strip()
            definition_similarity = 0.0
            if left_definition and right_definition:
                definition_similarity = SequenceMatcher(
                    None,
                    left_definition[:200],
                    right_definition[:200],
                ).ratio()
            if not left_definition or not right_definition:
                severity = "low"
            elif definition_similarity >= 0.6:
                severity = "medium"
            else:
                continue
            candidates.append(
                (
                    left,
                    right,
                    name_similarity,
                    definition_similarity,
                    severity,
                )
            )
    return candidates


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

    active_kps = [
        kp
        for kp in kps
        if kp.status in {"pending", "approved"}
    ]
    for kp in active_kps:
        evidence_count = db.scalar(
            select(func.count(EvidenceLink.id)).where(EvidenceLink.entity_type == "knowledge_point", EvidenceLink.entity_id == kp.id)
        ) or 0
        if evidence_count == 0:
            issues.append(("no_evidence_kp", "high", "知识点 {} 缺少证据".format(kp.kp_code), "knowledge_point", kp.id))
        if kp.confidence < low_confidence_threshold:
            issues.append(("low_confidence_kp", "low", "知识点 {} 置信度较低".format(kp.kp_code), "knowledge_point", kp.id))
    reviewed_distinct = _reviewed_distinct_pairs(db, version_id)
    for left, right, name_similarity, definition_similarity, severity in _duplicate_candidates(
        active_kps,
        reviewed_distinct,
    ):
        issues.append(
            (
                "duplicate_knowledge_point",
                severity,
                "知识点 {} 与 {} 疑似重复（名称={:.0%}, 定义={:.0%}）".format(
                    left.name,
                    right.name,
                    name_similarity,
                    definition_similarity,
                ),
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

    for kp in active_kps:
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

    if not active_kps:
        score = 0
    else:
        # 改进评分公式：用 issue 数量 / 总实体数 当作扣分比例（更线性）
        total_entities = len(active_kps) + len(relations)
        if total_entities == 0:
            score = 100
        else:
            penalty_points = sum({"high": 8, "medium": 4, "low": 1}[severity] for _, severity, _, _, _ in issues)
            # 每个 issue 平均扣分少一些，整体更宽容
            score = max(0, 100 - min(100, penalty_points * 100 // max(total_entities * 2, 1)))
    report = QualityReport(
        course_id=course_id,
        version_id=version_id,
        score=score,
        summary_json=dumps({"issue_count": len(issues), "knowledge_point_count": len(active_kps), "relation_count": len(relations)}),
    )
    db.add(report)
    db.flush()
    for issue_type, severity, message, entity_type, entity_id in issues:
        db.add(QualityIssue(report_id=report.id, issue_type=issue_type, severity=severity, message=message, entity_type=entity_type, entity_id=entity_id))
    db.commit()
    db.refresh(report)
    return report


def _quality_issues(db: Session, report_id: int) -> List[QualityIssue]:
    return db.execute(
        select(QualityIssue).where(QualityIssue.report_id == report_id)
    ).scalars().all()


def classify_issues_for_repair(issues: Iterable[QualityIssue]) -> Dict[str, List[dict]]:
    auto_actions = {
        "duplicate_knowledge_point": "llm_review_duplicate",
        "isolated_knowledge_point": "llm_connect",
        "no_evidence_relation": "backfill_evidence",
        "prerequisite_cycle": "break_cycle",
        "no_evidence_kp": "drop_unsubstantiated_orphan",
    }
    result: Dict[str, List[dict]] = {"auto_fixable": [], "needs_human": []}
    for issue in issues:
        item = {
            "type": issue.issue_type,
            "severity": issue.severity,
            "message": issue.message,
            "entity_type": issue.entity_type,
            "entity_id": issue.entity_id,
        }
        action = auto_actions.get(issue.issue_type)
        if action:
            item["action"] = action
            result["auto_fixable"].append(item)
        else:
            result["needs_human"].append(item)
    return result


def _json_content(text: str) -> Any:
    value = (text or "").strip()
    if value.startswith("```json"):
        value = value[7:]
    elif value.startswith("```"):
        value = value[3:]
    if value.endswith("```"):
        value = value[:-3]
    return loads(value.strip(), [])


def _upsert_duplicate_review(
    db: Session,
    course_id: int,
    version_id: int,
    left_id: int,
    right_id: int,
    decision: str,
    confidence: float,
    reason: str,
    model_name: str,
) -> None:
    left_id, right_id = _pair_key(left_id, right_id)
    review = db.execute(
        select(DuplicatePairReview).where(
            DuplicatePairReview.version_id == version_id,
            DuplicatePairReview.left_kp_id == left_id,
            DuplicatePairReview.right_kp_id == right_id,
        )
    ).scalars().first()
    if review is None:
        review = DuplicatePairReview(
            course_id=course_id,
            version_id=version_id,
            left_kp_id=left_id,
            right_kp_id=right_id,
        )
        db.add(review)
    review.decision = decision
    review.confidence = confidence
    review.reason = reason[:500]
    review.model_name = model_name


async def _llm_review_duplicate_candidates(
    db: Session,
    course: Course,
    version_id: int,
    model_config_id: Optional[int],
    requested_by: Optional[int],
    limit: int = 500,
) -> Dict[str, Any]:
    active_kps = db.execute(
        select(KnowledgePoint).where(
            KnowledgePoint.version_id == version_id,
            KnowledgePoint.is_deleted == False,
            KnowledgePoint.status.in_(["pending", "approved"]),
        )
    ).scalars().all()
    ignored = _reviewed_distinct_pairs(db, version_id)
    candidates = _duplicate_candidates(active_kps, ignored)[:limit]
    if not candidates:
        return {"reviewed": 0, "merged": 0, "distinct": 0, "model_name": None}

    resolved = resolve_config(db, "chat", model_config_id)
    client = OpenAICompatibleClient(resolved)
    semaphore = asyncio.Semaphore(settings.llm_repair_concurrency)
    batches = [candidates[index:index + 12] for index in range(0, len(candidates), 12)]

    async def review_batch(batch):
        async with semaphore:
            items = []
            valid_pairs = {}
            for left, right, name_similarity, definition_similarity, _ in batch:
                pair_id = "{}:{}".format(*_pair_key(left.id, right.id))
                valid_pairs[pair_id] = (left.id, right.id)
                items.append({
                    "pair_id": pair_id,
                    "left": {"name": left.name, "definition": (left.definition or "")[:350]},
                    "right": {"name": right.name, "definition": (right.definition or "")[:350]},
                    "lexical_similarity": round(name_similarity, 3),
                    "definition_similarity": round(definition_similarity, 3),
                })
            messages = [
                {
                    "role": "system",
                    "content": (
                        "你是课程知识图谱去重审核员。严格区分同义重复和相关但不同的概念。"
                        "遍历次序、左右方向、插入与删除、栈与队列、前驱与后继等对立或并列概念必须判 distinct。"
                        "只输出 JSON 数组，不输出推理过程。"
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "逐对判断是否表示完全相同、可以安全合并的知识点：\n"
                        + json.dumps(items, ensure_ascii=False)
                        + '\n返回 [{"pair_id":"1:2","decision":"duplicate|distinct",'
                        '"confidence":0.0,"reason":"简短理由"}]。每个 pair_id 必须返回一次。'
                    ),
                },
            ]
            try:
                response = await client.complete(
                    messages,
                    db,
                    user_id=requested_by,
                    course_id=course.id,
                    module_name="auto_repair_duplicate",
                )
                parsed = _json_content(response.content)
            except Exception:
                return []
            output = []
            if not isinstance(parsed, list):
                return output
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                pair_id = str(item.get("pair_id", ""))
                if pair_id not in valid_pairs:
                    continue
                decision = str(item.get("decision", "")).lower()
                if decision not in {"duplicate", "distinct"}:
                    continue
                try:
                    confidence = max(0.0, min(1.0, float(item.get("confidence", 0))))
                except (TypeError, ValueError):
                    confidence = 0.0
                output.append({
                    "ids": valid_pairs[pair_id],
                    "decision": decision,
                    "confidence": confidence,
                    "reason": str(item.get("reason", ""))[:500],
                })
            return output

    decisions = []
    for future in asyncio.as_completed(
        [asyncio.create_task(review_batch(batch)) for batch in batches]
    ):
        decisions.extend(await future)

    merged = 0
    distinct = 0
    reviewed = 0
    for decision in decisions:
        left_id, right_id = decision["ids"]
        confidence = decision["confidence"]
        verdict = decision["decision"]
        if verdict == "distinct" and confidence >= 0.6:
            _upsert_duplicate_review(
                db,
                course.id,
                version_id,
                left_id,
                right_id,
                verdict,
                confidence,
                decision["reason"],
                resolved.model_name,
            )
            distinct += 1
            reviewed += 1
            continue
        if verdict != "duplicate" or confidence < 0.8:
            continue
        left = db.get(KnowledgePoint, left_id)
        right = db.get(KnowledgePoint, right_id)
        if (
            left is None
            or right is None
            or left.status not in {"pending", "approved"}
            or right.status not in {"pending", "approved"}
        ):
            continue
        keep, remove = (
            (left, right)
            if (left.confidence or 0, len(left.definition or "")) >=
               (right.confidence or 0, len(right.definition or ""))
            else (right, left)
        )
        _upsert_duplicate_review(
            db,
            course.id,
            version_id,
            left_id,
            right_id,
            verdict,
            confidence,
            decision["reason"],
            resolved.model_name,
        )
        _apply_kp_merge(
            db,
            keep,
            remove,
            "DeepSeek 自动去重：{}".format(decision["reason"]),
            commit=False,
        )
        merged += 1
        reviewed += 1
    db.commit()
    return {
        "reviewed": reviewed,
        "merged": merged,
        "distinct": distinct,
        "model_name": resolved.model_name,
    }


def _merge_exact_duplicates(db: Session, version_id: int) -> int:
    kps = db.execute(
        select(KnowledgePoint).where(
            KnowledgePoint.version_id == version_id,
            KnowledgePoint.is_deleted == False,
            KnowledgePoint.status.in_(["pending", "approved"]),
        )
    ).scalars().all()
    groups: Dict[str, List[KnowledgePoint]] = {}
    for kp in kps:
        groups.setdefault(kp.normalized_name, []).append(kp)
    merged = 0
    for group in groups.values():
        if len(group) < 2:
            continue
        group.sort(
            key=lambda kp: ((kp.confidence or 0), len(kp.definition or "")),
            reverse=True,
        )
        keep = group[0]
        for remove in group[1:]:
            _apply_kp_merge(db, keep, remove, "规范化名称完全相同", commit=False)
            merged += 1
    if merged:
        db.commit()
    return merged


def _active_kp_relations(db: Session, version_id: int) -> List[KnowledgeRelation]:
    return db.execute(
        select(KnowledgeRelation).where(
            KnowledgeRelation.version_id == version_id,
            KnowledgeRelation.is_deleted == False,
            KnowledgeRelation.source_type == "knowledge_point",
            KnowledgeRelation.target_type == "knowledge_point",
        )
    ).scalars().all()


async def _llm_connect_isolated_kps(
    db: Session,
    course: Course,
    version_id: int,
    model_config_id: Optional[int],
    requested_by: Optional[int],
    limit: int = 1000,
) -> Dict[str, Any]:
    kps = db.execute(
        select(KnowledgePoint).where(
            KnowledgePoint.version_id == version_id,
            KnowledgePoint.is_deleted == False,
            KnowledgePoint.status.in_(["pending", "approved"]),
        ).order_by(KnowledgePoint.chapter_id, KnowledgePoint.id)
    ).scalars().all()
    if len(kps) < 2:
        return {"fixed": 0, "llm_fixed": 0, "fallback_fixed": 0, "model_name": None}
    relations = _active_kp_relations(db, version_id)
    connected_ids = {
        entity_id
        for relation in relations
        for entity_id in (relation.source_id, relation.target_id)
    }
    isolated = [kp for kp in kps if kp.id not in connected_ids][:limit]
    if not isolated:
        return {"fixed": 0, "llm_fixed": 0, "fallback_fixed": 0, "model_name": None}

    resolved = resolve_config(db, "chat", model_config_id)
    client = OpenAICompatibleClient(resolved)
    semaphore = asyncio.Semaphore(settings.llm_repair_concurrency)
    by_chapter: Dict[Optional[int], List[KnowledgePoint]] = {}
    for kp in kps:
        by_chapter.setdefault(kp.chapter_id, []).append(kp)
    batches = [isolated[index:index + 20] for index in range(0, len(isolated), 20)]

    async def connect_batch(batch):
        async with semaphore:
            chapter_ids = {kp.chapter_id for kp in batch}
            pool = [
                kp
                for chapter_id in chapter_ids
                for kp in by_chapter.get(chapter_id, [])
            ]
            if len(pool) < 2:
                pool = kps
            pool = pool[:80]
            source_ids = {kp.id for kp in batch}
            candidate_ids = {kp.id for kp in pool}
            prompt_data = {
                "sources": [
                    {"id": kp.id, "name": kp.name, "definition": (kp.definition or "")[:180]}
                    for kp in batch
                ],
                "candidates": [
                    {"id": kp.id, "name": kp.name}
                    for kp in pool
                ],
            }
            messages = [
                {
                    "role": "system",
                    "content": (
                        "你是课程知识图谱关系修复器。为每个孤立知识点选择语义最相关的另一个知识点。"
                        "只建立 RELATED_TO，禁止自环；每个 source 必须返回一次。只输出 JSON 数组。"
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        json.dumps(prompt_data, ensure_ascii=False)
                        + '\n返回 [{"source_id":1,"target_id":2,"confidence":0.0,'
                        '"reason":"简短关系说明"}]。'
                    ),
                },
            ]
            try:
                response = await client.complete(
                    messages,
                    db,
                    user_id=requested_by,
                    course_id=course.id,
                    module_name="auto_repair_relation",
                )
                parsed = _json_content(response.content)
            except Exception:
                return []
            if not isinstance(parsed, list):
                return []
            suggestions = []
            for item in parsed:
                if not isinstance(item, dict):
                    continue
                try:
                    source_id = int(item.get("source_id"))
                    target_id = int(item.get("target_id"))
                    confidence = max(0.0, min(1.0, float(item.get("confidence", 0.7))))
                except (TypeError, ValueError):
                    continue
                if (
                    source_id not in source_ids
                    or target_id not in candidate_ids
                    or source_id == target_id
                ):
                    continue
                suggestions.append({
                    "source_id": source_id,
                    "target_id": target_id,
                    "confidence": confidence,
                    "reason": str(item.get("reason", ""))[:300],
                })
            return suggestions

    suggestions = []
    for future in asyncio.as_completed(
        [asyncio.create_task(connect_batch(batch)) for batch in batches]
    ):
        suggestions.extend(await future)
    suggested_source_ids = {item["source_id"] for item in suggestions}
    missing_sources = [kp for kp in isolated if kp.id not in suggested_source_ids]
    if missing_sources:
        retry_batches = [
            missing_sources[index:index + 10]
            for index in range(0, len(missing_sources), 10)
        ]
        for future in asyncio.as_completed(
            [asyncio.create_task(connect_batch(batch)) for batch in retry_batches]
        ):
            suggestions.extend(await future)

    kp_by_id = {kp.id: kp for kp in kps}
    evidence_by_kp: Dict[int, EvidenceLink] = {}
    for evidence in db.execute(
        select(EvidenceLink).where(
            EvidenceLink.version_id == version_id,
            EvidenceLink.entity_type == "knowledge_point",
        ).order_by(EvidenceLink.id)
    ).scalars():
        evidence_by_kp.setdefault(evidence.entity_id, evidence)
    existing_keys = {
        (relation.source_id, relation.target_id, relation.relation_type)
        for relation in relations
    }
    fixed_sources: Set[int] = set()
    llm_fixed = 0

    def add_relation(source: KnowledgePoint, target: KnowledgePoint, confidence: float, reason: str) -> bool:
        key = (source.id, target.id, "RELATED_TO")
        if source.id == target.id or key in existing_keys:
            return False
        relation = KnowledgeRelation(
            relation_code=next_code(db, course, "REL"),
            course_id=course.id,
            version_id=version_id,
            source_type="knowledge_point",
            source_id=source.id,
            source_code=source.kp_code,
            target_type="knowledge_point",
            target_id=target.id,
            target_code=target.kp_code,
            relation_type="RELATED_TO",
            description=reason or "DeepSeek 自动修复孤立节点",
            confidence=confidence,
            status="approved",
            created_by_agent="auto_repair:{}".format(resolved.model_name),
        )
        db.add(relation)
        db.flush()
        source_evidence = evidence_by_kp.get(source.id) or evidence_by_kp.get(target.id)
        if source_evidence:
            db.add(EvidenceLink(
                course_id=course.id,
                version_id=version_id,
                entity_type="relation",
                entity_id=relation.id,
                document_id=source_evidence.document_id,
                chunk_id=source_evidence.chunk_id,
                element_id=source_evidence.element_id,
                asset_id=source_evidence.asset_id,
                quote=source_evidence.quote,
                confidence=min(source_evidence.confidence or 0.7, confidence),
            ))
        existing_keys.add(key)
        fixed_sources.add(source.id)
        return True

    for suggestion in suggestions:
        source = kp_by_id.get(suggestion["source_id"])
        target = kp_by_id.get(suggestion["target_id"])
        if source and target and source.id not in fixed_sources:
            if add_relation(
                source,
                target,
                suggestion["confidence"],
                suggestion["reason"],
            ):
                llm_fixed += 1

    fallback_fixed = 0
    for source in isolated:
        if source.id in fixed_sources:
            continue
        candidates = [
            kp
            for kp in by_chapter.get(source.chapter_id, [])
            if kp.id != source.id
        ] or [kp for kp in kps if kp.id != source.id]
        target = max(
            candidates,
            key=lambda kp: SequenceMatcher(
                None,
                source.normalized_name,
                kp.normalized_name,
            ).ratio(),
        )
        if add_relation(source, target, 0.65, "规则兜底：同章节语义相近"):
            fallback_fixed += 1
    db.commit()
    return {
        "fixed": llm_fixed + fallback_fixed,
        "llm_fixed": llm_fixed,
        "fallback_fixed": fallback_fixed,
        "model_name": resolved.model_name,
    }


def _backfill_relation_evidence(db: Session, version_id: int, limit: int = 2000) -> int:
    relation_ids_with_evidence = set(
        db.execute(
            select(EvidenceLink.entity_id).where(
                EvidenceLink.version_id == version_id,
                EvidenceLink.entity_type == "relation",
            )
        ).scalars()
    )
    evidence_by_entity: Dict[Tuple[str, int], EvidenceLink] = {}
    for evidence in db.execute(
        select(EvidenceLink).where(EvidenceLink.version_id == version_id).order_by(EvidenceLink.id)
    ).scalars():
        evidence_by_entity.setdefault((evidence.entity_type, evidence.entity_id), evidence)
    relations = db.execute(
        select(KnowledgeRelation).where(
            KnowledgeRelation.version_id == version_id,
            KnowledgeRelation.is_deleted == False,
            KnowledgeRelation.relation_type != "CONTAINS",
        )
    ).scalars().all()
    filled = 0
    for relation in relations:
        if relation.id in relation_ids_with_evidence or filled >= limit:
            continue
        evidence = (
            evidence_by_entity.get((relation.source_type, relation.source_id))
            or evidence_by_entity.get((relation.target_type, relation.target_id))
        )
        if evidence is None:
            continue
        db.add(EvidenceLink(
            course_id=relation.course_id,
            version_id=version_id,
            entity_type="relation",
            entity_id=relation.id,
            document_id=evidence.document_id,
            chunk_id=evidence.chunk_id,
            element_id=evidence.element_id,
            asset_id=evidence.asset_id,
            quote=evidence.quote,
            confidence=min(evidence.confidence or 0.7, relation.confidence or 0.7),
        ))
        filled += 1
    if filled:
        db.commit()
    return filled


def _break_prerequisite_cycles(db: Session, version_id: int) -> int:
    broken = 0
    while True:
        relations = db.execute(
            select(KnowledgeRelation).where(
                KnowledgeRelation.version_id == version_id,
                KnowledgeRelation.is_deleted == False,
                KnowledgeRelation.relation_type == "PREREQUISITE_OF",
                KnowledgeRelation.source_type == "knowledge_point",
                KnowledgeRelation.target_type == "knowledge_point",
            )
        ).scalars().all()
        outgoing: Dict[int, List[KnowledgeRelation]] = {}
        for relation in relations:
            outgoing.setdefault(relation.source_id, []).append(relation)
        visiting: Set[int] = set()
        visited: Set[int] = set()
        path: List[KnowledgeRelation] = []
        cycle: List[KnowledgeRelation] = []

        def dfs(node_id: int) -> bool:
            if node_id in visited:
                return False
            visiting.add(node_id)
            for relation in outgoing.get(node_id, []):
                if relation.target_id in visiting:
                    start = next(
                        (
                            index
                            for index, edge in enumerate(path)
                            if edge.source_id == relation.target_id
                        ),
                        0,
                    )
                    cycle.extend(path[start:] + [relation])
                    return True
                path.append(relation)
                if dfs(relation.target_id):
                    return True
                path.pop()
            visiting.discard(node_id)
            visited.add(node_id)
            return False

        found = any(dfs(node_id) for node_id in list(outgoing) if node_id not in visited)
        if not found or not cycle:
            break
        weakest = min(cycle, key=lambda relation: (relation.confidence or 0, -relation.id))
        weakest.is_deleted = True
        broken += 1
        db.flush()
    if broken:
        db.commit()
    return broken


def _drop_unsubstantiated_orphans(db: Session, version_id: int) -> int:
    evidence_ids = set(
        db.execute(
            select(EvidenceLink.entity_id).where(
                EvidenceLink.version_id == version_id,
                EvidenceLink.entity_type == "knowledge_point",
            )
        ).scalars()
    )
    connected_ids = {
        entity_id
        for relation in _active_kp_relations(db, version_id)
        for entity_id in (relation.source_id, relation.target_id)
    }
    candidates = db.execute(
        select(KnowledgePoint).where(
            KnowledgePoint.version_id == version_id,
            KnowledgePoint.is_deleted == False,
            KnowledgePoint.status == "pending",
            KnowledgePoint.confidence < 0.35,
        )
    ).scalars().all()
    dropped = 0
    for kp in candidates:
        if kp.id in evidence_ids or kp.id in connected_ids:
            continue
        kp.is_deleted = True
        dropped += 1
    if dropped:
        db.commit()
    return dropped


async def auto_repair_version(
    db: Session,
    course_id: int,
    version_id: int,
    max_rounds: int = 8,
    target_issue_count: int = 9,
    model_config_id: Optional[int] = None,
    requested_by: Optional[int] = None,
) -> Dict[str, Any]:
    """Iterate DeepSeek review + deterministic structural repair until <10 issues."""
    course = db.get(Course, course_id)
    version = db.get(GraphVersion, version_id)
    if course is None or version is None or version.course_id != course_id:
        raise HTTPException(status_code=404, detail="GRAPH_VERSION_NOT_FOUND")
    max_rounds = max(1, min(10, max_rounds))
    target_issue_count = max(0, min(1000, target_issue_count))
    history: List[dict] = []
    model_name = None
    previous_issue_count: Optional[int] = None

    def goal_reached(issues: List[QualityIssue]) -> bool:
        return (
            len(issues) <= target_issue_count
            and not any(issue.severity == "high" for issue in issues)
        )

    for round_index in range(1, max_rounds + 1):
        before_report = validate_graph(db, course_id, version_id)
        before_issues = _quality_issues(db, before_report.id)
        if goal_reached(before_issues):
            break
        actions = []

        exact_merged = _merge_exact_duplicates(db, version_id)
        if exact_merged:
            actions.append({"action": "merge_exact_duplicates", "merged": exact_merged})

        if any(issue.issue_type == "duplicate_knowledge_point" for issue in before_issues):
            review = await _llm_review_duplicate_candidates(
                db,
                course,
                version_id,
                model_config_id,
                requested_by,
            )
            model_name = review.get("model_name") or model_name
            if review["reviewed"]:
                actions.append({"action": "deepseek_review_duplicates", **review})

        dropped = _drop_unsubstantiated_orphans(db, version_id)
        if dropped:
            actions.append({"action": "drop_unsubstantiated_orphans", "dropped": dropped})

        cycles_broken = _break_prerequisite_cycles(db, version_id)
        if cycles_broken:
            actions.append({"action": "break_prerequisite_cycles", "fixed": cycles_broken})

        # Merge first, then connect. This prevents a merge from creating new
        # isolated survivors that are only repaired on the next manual run.
        interim_report = validate_graph(db, course_id, version_id)
        interim_issues = _quality_issues(db, interim_report.id)
        if any(issue.issue_type == "isolated_knowledge_point" for issue in interim_issues):
            connection = await _llm_connect_isolated_kps(
                db,
                course,
                version_id,
                model_config_id,
                requested_by,
            )
            model_name = connection.get("model_name") or model_name
            if connection["fixed"]:
                actions.append({"action": "deepseek_connect_isolated", **connection})

        evidence_filled = _backfill_relation_evidence(db, version_id)
        if evidence_filled:
            actions.append({"action": "backfill_relation_evidence", "filled": evidence_filled})

        after_report = validate_graph(db, course_id, version_id)
        after_issues = _quality_issues(db, after_report.id)
        history.append({
            "round": round_index,
            "score_before": before_report.score or 0,
            "issues_before": len(before_issues),
            "score_after": after_report.score or 0,
            "issues_after": len(after_issues),
            "actions": actions,
        })
        if goal_reached(after_issues):
            break
        if not actions or (
            previous_issue_count is not None
            and len(after_issues) >= previous_issue_count
        ):
            break
        previous_issue_count = len(after_issues)

    final_report = validate_graph(db, course_id, version_id)
    final_issues = _quality_issues(db, final_report.id)
    final_classified = classify_issues_for_repair(final_issues)
    version.quality_score = final_report.score or 0
    version.summary_json = final_report.summary_json
    if version.status in {"draft", "superseded"}:
        version.status = "waiting_review"
        if requested_by is not None:
            audit(
                db,
                requested_by,
                "submit_repaired_graph_for_review",
                course_id,
                "graph_version",
                version.id,
                after={
                    "quality_score": version.quality_score,
                    "issue_count": len(final_issues),
                },
            )
    db.commit()
    return {
        "rounds": history,
        "model_name": model_name,
        "target_issue_count": target_issue_count,
        "target_reached": goal_reached(final_issues),
        "final_score": final_report.score or 0,
        "final_issue_count": len(final_issues),
        "needs_human_count": len(final_classified["needs_human"]),
        "needs_human_sample": final_classified["needs_human"][:20],
    }
