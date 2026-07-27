"""教师调整智能体：教师用自然语言描述需求，agent 通过工具搜索和调整图谱。"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import (
    Chapter,
    Course,
    EvidenceLink,
    GraphVersion,
    KnowledgePoint,
    KnowledgeRelation,
)
from app.integrations.llm.client import OpenAICompatibleClient, resolve_config
from app.services import agent_config_service
from app.utils.codes import next_code

logger = logging.getLogger(__name__)


AGENT_SYSTEM_PROMPT = """你是课程知识图谱的智能调整助手。教师会用自然语言描述应该如何调整挂载位置、章节结构、关系等。

你的工作流程：
1. 仔细理解教师需求
2. 使用 search_knowledge_points / get_knowledge_point / get_chapter / list_chapters 等工具搜索相关实体
3. 必要时使用 find_related_points 探索关联
4. 使用以下工具修改图谱：
   - 知识点：update_knowledge_point / set_knowledge_point_chapter / merge_knowledge_points
   - 关系：create_relation / delete_relation
   - 章节：create_chapter / update_chapter / merge_chapters / delete_chapter
   - 状态：approve_knowledge_point / reject_knowledge_point / approve_chapter / reject_chapter
5. 完成所有调整后，用一句话总结做了什么

注意：
- 不要凭空猜测 ID，先用 search 工具找实体
- 修改前必须先确认找到正确实体
- 操作完成后简短说明，便于教师核对
"""


def _tool(name: str, description: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": parameters,
        },
    }


AGENT_TOOLS: List[Dict[str, Any]] = [
    _tool(
        "search_knowledge_points",
        "按关键词搜索知识点。返回匹配的 KP 列表（含 id、name、status、confidence、chapter）。",
        {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词（名称/定义/别名）"},
                "limit": {"type": "integer", "description": "返回数量，默认 10"},
                "include_approved": {"type": "boolean", "description": "是否包含已通过 KP，默认 true"},
            },
            "required": ["query"],
        },
    ),
    _tool(
        "get_knowledge_point",
        "获取单个知识点的完整信息。",
        {
            "type": "object",
            "properties": {"kp_id": {"type": "integer", "description": "知识点 ID"}},
            "required": ["kp_id"],
        },
    ),
    _tool(
        "get_chapter",
        "获取章节信息。",
        {
            "type": "object",
            "properties": {"chapter_id": {"type": "integer", "description": "章节 ID"}},
            "required": ["chapter_id"],
        },
    ),
    _tool(
        "list_chapters",
        "列出所有章节。",
        {"type": "object", "properties": {}, "required": []},
    ),
    _tool(
        "find_related_points",
        "找出与指定知识点相关的 KP（已经存在的关系 + 同章节 + 同名近似）。",
        {
            "type": "object",
            "properties": {"kp_id": {"type": "integer", "description": "知识点 ID"}},
            "required": ["kp_id"],
        },
    ),
    _tool(
        "update_knowledge_point",
        "更新知识点字段（name/definition/aliases/importance/difficulty/confidence）。",
        {
            "type": "object",
            "properties": {
                "kp_id": {"type": "integer"},
                "name": {"type": "string"},
                "definition": {"type": "string"},
                "aliases": {"type": "array", "items": {"type": "string"}},
                "importance": {"type": "string", "enum": ["low", "medium", "high"]},
                "difficulty": {"type": "integer", "minimum": 1, "maximum": 5},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            },
            "required": ["kp_id"],
        },
    ),
    _tool(
        "set_knowledge_point_chapter",
        "把知识点挂载到指定章节（移动位置）。",
        {
            "type": "object",
            "properties": {
                "kp_id": {"type": "integer"},
                "chapter_id": {"type": "integer"},
            },
            "required": ["kp_id", "chapter_id"],
        },
    ),
    _tool(
        "create_relation",
        "创建一条知识点关系（PREREQUISITE_OF 前驱 / SUB_CONCEPT_OF 子概念 / RELATED_TO 相关）。",
        {
            "type": "object",
            "properties": {
                "source_id": {"type": "integer", "description": "源 KP ID"},
                "target_id": {"type": "integer", "description": "目标 KP ID"},
                "relation_type": {"type": "string", "enum": ["PREREQUISITE_OF", "SUB_CONCEPT_OF", "RELATED_TO"]},
                "description": {"type": "string"},
            },
            "required": ["source_id", "target_id", "relation_type"],
        },
    ),
    _tool(
        "delete_relation",
        "删除一条关系。",
        {
            "type": "object",
            "properties": {"relation_id": {"type": "integer"}},
            "required": ["relation_id"],
        },
    ),
    _tool(
        "approve_knowledge_point",
        "把知识点状态从 pending 改为 approved。",
        {
            "type": "object",
            "properties": {"kp_id": {"type": "integer"}},
            "required": ["kp_id"],
        },
    ),
    _tool(
        "reject_knowledge_point",
        "驳回知识点（标记为 rejected，不进入图谱）。",
        {
            "type": "object",
            "properties": {"kp_id": {"type": "integer"}, "reason": {"type": "string"}},
            "required": ["kp_id"],
        },
    ),
    _tool(
        "merge_knowledge_points",
        "合并两个知识点：保留 keep_id，remove_id 被标记为 merged；关系/证据转移到 keep_id 上。",
        {
            "type": "object",
            "properties": {
                "keep_id": {"type": "integer", "description": "要保留的 KP ID"},
                "remove_id": {"type": "integer", "description": "要合并掉的 KP ID"},
            },
            "required": ["keep_id", "remove_id"],
        },
    ),
    _tool(
        "create_chapter",
        "新建一个章节。",
        {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "level": {"type": "integer", "minimum": 1, "maximum": 6},
                "parent_id": {"type": "integer"},
                "order_index": {"type": "integer"},
            },
            "required": ["title"],
        },
    ),
    _tool(
        "update_chapter",
        "更新章节字段（title/level/order_index/confidence）。",
        {
            "type": "object",
            "properties": {
                "chapter_id": {"type": "integer"},
                "title": {"type": "string"},
                "level": {"type": "integer"},
                "order_index": {"type": "integer"},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "parent_id": {"type": "integer"},
            },
            "required": ["chapter_id"],
        },
    ),
    _tool(
        "merge_chapters",
        "合并两个章节：保留 keep_id，把 remove_id 下的 KP 和证据搬到 keep_id 下，然后删除 remove_id。",
        {
            "type": "object",
            "properties": {
                "keep_id": {"type": "integer"},
                "remove_id": {"type": "integer"},
            },
            "required": ["keep_id", "remove_id"],
        },
    ),
    _tool(
        "delete_chapter",
        "删除一个章节（会清空其下 KP 的 chapter_id 关联）。",
        {
            "type": "object",
            "properties": {"chapter_id": {"type": "integer"}},
            "required": ["chapter_id"],
        },
    ),
    _tool(
        "approve_chapter",
        "把章节状态从 pending 改为 approved。",
        {
            "type": "object",
            "properties": {"chapter_id": {"type": "integer"}},
            "required": ["chapter_id"],
        },
    ),
    _tool(
        "reject_chapter",
        "驳回章节。",
        {
            "type": "object",
            "properties": {"chapter_id": {"type": "integer"}, "reason": {"type": "string"}},
            "required": ["chapter_id"],
        },
    ),
    _tool(
        "auto_connect_isolated",
        "自动修复孤立知识点：找出当前版本没有 KP-PREREQUISITE/RELATED 关系的 KP，给它们建立 RELATED_TO 关系（连接到同章节最相关的 KP）。返回修复统计。",
        {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "最多修复多少个孤立 KP，默认 50"},
            },
            "required": [],
        },
    ),
    _tool(
        "auto_merge_duplicates",
        "基于名称/定义相似度自动合并重复 KP（SequenceMatcher >= 0.85 高精度阈值）。返回合并数和剩下的高相似候选。",
        {
            "type": "object",
            "properties": {
                "threshold": {"type": "number", "description": "相似度阈值 0.0~1.0，默认 0.85"},
                "limit": {"type": "integer", "description": "最多合并多少对，默认 100"},
            },
            "required": [],
        },
    ),
    _tool(
        "backfill_relation_evidence",
        "为所有没有证据的关系自动补充证据（从源 KP 的证据链接复制）。返回补充数量。",
        {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "最多补充多少个，默认 500"},
            },
            "required": [],
        },
    ),
]


def _kp_to_dict(kp: KnowledgePoint) -> Dict[str, Any]:
    return {
        "id": kp.id,
        "name": kp.name,
        "normalized_name": kp.normalized_name,
        "definition": kp.definition,
        "status": kp.status,
        "confidence": kp.confidence,
        "chapter_id": kp.chapter_id,
        "kp_code": kp.kp_code,
    }


def _chapter_to_dict(ch: Chapter) -> Dict[str, Any]:
    return {
        "id": ch.id,
        "title": ch.title,
        "chapter_code": ch.chapter_code,
        "level": ch.level,
    }


def _execute_tool(
    db: Session,
    tool_name: str,
    args: Dict[str, Any],
    version_id: int,
    course_id: int,
) -> Dict[str, Any]:
    """Execute one tool. Returns a dict with 'ok' and either 'data' or 'error'."""
    try:
        if tool_name == "search_knowledge_points":
            query = (args.get("query") or "").strip()
            limit = int(args.get("limit") or 10)
            include_approved = bool(args.get("include_approved", True))
            if not query:
                return {"ok": False, "error": "query 不能为空"}
            stmt = select(KnowledgePoint).where(
                KnowledgePoint.version_id == version_id,
                KnowledgePoint.is_deleted == False,
            )
            if not include_approved:
                stmt = stmt.where(KnowledgePoint.status != "approved")
            like = f"%{query}%"
            stmt = stmt.where(
                or_(
                    KnowledgePoint.name.like(like),
                    KnowledgePoint.definition.like(like),
                    KnowledgePoint.aliases_json.like(like),
                )
            ).limit(limit)
            kps = db.execute(stmt).scalars().all()
            return {"ok": True, "data": {
                "count": len(kps),
                "items": [_kp_to_dict(k) for k in kps],
            }}

        if tool_name == "get_knowledge_point":
            kp = db.get(KnowledgePoint, args["kp_id"])
            if not kp or kp.is_deleted or kp.version_id != version_id:
                return {"ok": False, "error": f"KP {args['kp_id']} 不存在"}
            return {"ok": True, "data": _kp_to_dict(kp)}

        if tool_name == "get_chapter":
            ch = db.get(Chapter, args["chapter_id"])
            if not ch or ch.version_id != version_id:
                return {"ok": False, "error": f"Chapter {args['chapter_id']} 不存在"}
            return {"ok": True, "data": _chapter_to_dict(ch)}

        if tool_name == "list_chapters":
            chs = db.execute(
                select(Chapter).where(
                    Chapter.version_id == version_id,
                ).order_by(Chapter.order_index)
            ).scalars().all()
            return {"ok": True, "data": {
                "count": len(chs),
                "items": [_chapter_to_dict(c) for c in chs],
            }}

        if tool_name == "find_related_points":
            kp_id = args["kp_id"]
            kp = db.get(KnowledgePoint, kp_id)
            if not kp or kp.version_id != version_id:
                return {"ok": False, "error": f"KP {kp_id} 不存在"}
            rels_out = db.execute(
                select(KnowledgeRelation).where(
                    KnowledgeRelation.version_id == version_id,
                    KnowledgeRelation.is_deleted == False,
                    or_(
                        KnowledgeRelation.source_id == kp_id,
                        KnowledgeRelation.target_id == kp_id,
                    ),
                )
            ).scalars().all()
            rel_items = [{
                "id": r.id,
                "type": r.relation_type,
                "other_kp_id": r.target_id if r.source_id == kp_id else r.source_id,
                "direction": "outgoing" if r.source_id == kp_id else "incoming",
                "description": r.description,
            } for r in rels_out]
            same_chapter = []
            if kp.chapter_id:
                same_chapter = db.execute(
                    select(KnowledgePoint).where(
                        KnowledgePoint.version_id == version_id,
                        KnowledgePoint.chapter_id == kp.chapter_id,
                        KnowledgePoint.id != kp.id,
                        KnowledgePoint.is_deleted == False,
                    ).limit(20)
                ).scalars().all()
            return {"ok": True, "data": {
                "kp_id": kp_id,
                "relations": rel_items,
                "same_chapter": [_kp_to_dict(k) for k in same_chapter],
            }}

        if tool_name == "update_knowledge_point":
            kp = db.get(KnowledgePoint, args["kp_id"])
            if not kp or kp.version_id != version_id or kp.is_deleted:
                return {"ok": False, "error": "KP 不存在或已删除"}
            changed = []
            for field in ("name", "definition", "importance", "difficulty", "confidence"):
                if field in args and args[field] is not None:
                    old = getattr(kp, field)
                    new = args[field]
                    if field == "confidence":
                        new = max(0.0, min(1.0, float(new)))
                    if old != new:
                        setattr(kp, field, new)
                        changed.append(field)
            if "aliases" in args and args["aliases"] is not None:
                kp.aliases_json = json.dumps(args["aliases"], ensure_ascii=False)
                changed.append("aliases")
            db.commit()
            db.refresh(kp)
            return {"ok": True, "data": {"kp_id": kp.id, "changed": changed, "kp": _kp_to_dict(kp)}}

        if tool_name == "set_knowledge_point_chapter":
            kp = db.get(KnowledgePoint, args["kp_id"])
            ch = db.get(Chapter, args["chapter_id"])
            if not kp or kp.version_id != version_id or kp.is_deleted:
                return {"ok": False, "error": "KP 不存在"}
            if not ch or ch.version_id != version_id:
                return {"ok": False, "error": "Chapter 不存在"}
            old_chapter = kp.chapter_id
            kp.chapter_id = ch.id
            db.commit()
            return {"ok": True, "data": {
                "kp_id": kp.id,
                "old_chapter_id": old_chapter,
                "new_chapter_id": ch.id,
            }}

        if tool_name == "create_relation":
            source = db.get(KnowledgePoint, args["source_id"])
            target = db.get(KnowledgePoint, args["target_id"])
            if not source or source.version_id != version_id or source.is_deleted:
                return {"ok": False, "error": f"source KP {args['source_id']} 不存在"}
            if not target or target.version_id != version_id or target.is_deleted:
                return {"ok": False, "error": f"target KP {args['target_id']} 不存在"}
            rtype = args["relation_type"]
            valid = {"PREREQUISITE_OF", "SUB_CONCEPT_OF", "RELATED_TO", "PART_OF", "EXAMPLE_OF", "DERIVED_FROM"}
            if rtype not in valid:
                return {"ok": False, "error": f"relation_type {rtype} 不支持"}
            exists = db.execute(
                select(KnowledgeRelation).where(
                    KnowledgeRelation.version_id == version_id,
                    KnowledgeRelation.source_type == "knowledge_point",
                    KnowledgeRelation.source_id == source.id,
                    KnowledgeRelation.target_type == "knowledge_point",
                    KnowledgeRelation.target_id == target.id,
                    KnowledgeRelation.relation_type == rtype,
                    KnowledgeRelation.is_deleted == False,
                )
            ).scalars().first()
            if exists:
                return {"ok": True, "data": {"relation_id": exists.id, "already_existed": True}}
            course = source.course
            rel = KnowledgeRelation(
                relation_code=next_code(db, course, "REL"),
                course_id=course_id,
                version_id=version_id,
                source_type="knowledge_point",
                source_id=source.id,
                source_code=source.kp_code,
                target_type="knowledge_point",
                target_id=target.id,
                target_code=target.kp_code,
                relation_type=rtype,
                description=args.get("description") or "教师通过 agent 添加",
                confidence=0.9,
                status="approved",
                created_by_agent="teacher_agent",
            )
            db.add(rel)
            db.commit()
            db.refresh(rel)
            return {"ok": True, "data": {
                "relation_id": rel.id,
                "source_id": source.id,
                "target_id": target.id,
                "type": rtype,
            }}

        if tool_name == "delete_relation":
            rel = db.get(KnowledgeRelation, args["relation_id"])
            if not rel or rel.version_id != version_id:
                return {"ok": False, "error": "关系不存在"}
            rel.is_deleted = True
            db.commit()
            return {"ok": True, "data": {"relation_id": rel.id, "deleted": True}}

        if tool_name == "approve_knowledge_point":
            kp = db.get(KnowledgePoint, args["kp_id"])
            if not kp or kp.version_id != version_id or kp.is_deleted:
                return {"ok": False, "error": "KP 不存在"}
            kp.status = "approved"
            if kp.confidence < 0.7:
                kp.confidence = 0.8
            db.commit()
            return {"ok": True, "data": {"kp_id": kp.id, "status": "approved"}}

        if tool_name == "reject_knowledge_point":
            kp = db.get(KnowledgePoint, args["kp_id"])
            if not kp or kp.version_id != version_id or kp.is_deleted:
                return {"ok": False, "error": "KP 不存在"}
            kp.status = "rejected"
            db.commit()
            return {"ok": True, "data": {"kp_id": kp.id, "status": "rejected", "reason": args.get("reason")}}

        if tool_name == "merge_knowledge_points":
            keep_id = args["keep_id"]
            remove_id = args["remove_id"]
            if keep_id == remove_id:
                return {"ok": False, "error": "keep_id 与 remove_id 不能相同"}
            keep = db.get(KnowledgePoint, keep_id)
            remove = db.get(KnowledgePoint, remove_id)
            if not keep or keep.version_id != version_id or keep.is_deleted:
                return {"ok": False, "error": f"keep_id={keep_id} 不存在"}
            if not remove or remove.version_id != version_id or remove.is_deleted:
                return {"ok": False, "error": f"remove_id={remove_id} 不存在"}
            # 直接复用 task_service 的合并逻辑
            from app.services.task_service import _apply_kp_merge
            info = _apply_kp_merge(db, keep, remove, "agent 合并")
            return {"ok": True, "data": {
                "keep_id": keep.id,
                "keep_name": keep.name,
                "remove_id": remove.id,
                "remove_name": remove.name,
                "transferred_rels": info["transferred_rels"],
            }}

        if tool_name == "create_chapter":
            course = db.get(Course, course_id)
            from app.utils.codes import next_code
            new_ch = Chapter(
                chapter_code=next_code(db, course, "CH"),
                course_id=course_id,
                version_id=version_id,
                title=args["title"],
                level=int(args.get("level") or 1),
                parent_id=args.get("parent_id"),
                order_index=int(args.get("order_index") or 0),
                status="approved",
                confidence=0.9,
            )
            db.add(new_ch)
            db.commit()
            db.refresh(new_ch)
            return {"ok": True, "data": _chapter_to_dict(new_ch)}

        if tool_name == "update_chapter":
            ch = db.get(Chapter, args["chapter_id"])
            if not ch or ch.version_id != version_id:
                return {"ok": False, "error": "章节不存在"}
            for f in ("title", "level", "order_index", "parent_id"):
                if f in args and args[f] is not None:
                    setattr(ch, f, args[f])
            if "confidence" in args and args["confidence"] is not None:
                ch.confidence = max(0.0, min(1.0, float(args["confidence"])))
            db.commit()
            db.refresh(ch)
            return {"ok": True, "data": _chapter_to_dict(ch)}

        if tool_name == "merge_chapters":
            keep = db.get(Chapter, args["keep_id"])
            remove = db.get(Chapter, args["remove_id"])
            if not keep or keep.version_id != version_id:
                return {"ok": False, "error": f"keep_id={args['keep_id']} 不存在"}
            if not remove or remove.version_id != version_id:
                return {"ok": False, "error": f"remove_id={args['remove_id']} 不存在"}
            if keep.id == remove.id:
                return {"ok": False, "error": "keep_id 与 remove_id 不能相同"}
            # 把 remove 下的 KP 搬到 keep
            moved = db.execute(
                select(KnowledgePoint).where(
                    KnowledgePoint.version_id == version_id,
                    KnowledgePoint.chapter_id == remove.id,
                )
            ).scalars().all()
            for kp in moved:
                kp.chapter_id = keep.id
            # 删除 remove
            remove.title = f"[merged-into-{keep.id}] " + remove.title
            db.delete(remove)
            db.commit()
            return {"ok": True, "data": {
                "keep_id": keep.id,
                "keep_title": keep.title,
                "removed_id": args["remove_id"],
                "moved_kps": len(moved),
            }}

        if tool_name == "delete_chapter":
            ch = db.get(Chapter, args["chapter_id"])
            if not ch or ch.version_id != version_id:
                return {"ok": False, "error": "章节不存在"}
            # 把 KP 的 chapter_id 清空（不放进任何章节）
            moved = db.execute(
                select(KnowledgePoint).where(
                    KnowledgePoint.version_id == version_id,
                    KnowledgePoint.chapter_id == ch.id,
                )
            ).scalars().all()
            for kp in moved:
                kp.chapter_id = None
            # 转移 chapter-KP CONTAINS 关系到 remove 章节
            db.execute(
                select(KnowledgeRelation).where(
                    KnowledgeRelation.version_id == version_id,
                    KnowledgeRelation.source_id == ch.id,
                )
            ).scalars().all()
            db.query(KnowledgeRelation).filter(
                KnowledgeRelation.version_id == version_id,
                KnowledgeRelation.source_id == ch.id,
            ).update({"is_deleted": True})
            db.delete(ch)
            db.commit()
            return {"ok": True, "data": {"deleted_id": ch.id, "moved_kps": len(moved)}}

        if tool_name == "approve_chapter":
            ch = db.get(Chapter, args["chapter_id"])
            if not ch or ch.version_id != version_id:
                return {"ok": False, "error": "章节不存在"}
            ch.status = "approved"
            if ch.confidence < 0.7:
                ch.confidence = 0.85
            db.commit()
            return {"ok": True, "data": _chapter_to_dict(ch)}

        if tool_name == "reject_chapter":
            ch = db.get(Chapter, args["chapter_id"])
            if not ch or ch.version_id != version_id:
                return {"ok": False, "error": "章节不存在"}
            ch.status = "rejected"
            db.commit()
            return {"ok": True, "data": _chapter_to_dict(ch)}

        if tool_name == "auto_connect_isolated":
            from app.utils.codes import next_code
            limit = int(args.get("limit") or 50)
            # 找出没有 KP 关系（PREREQUISITE_OF/SUB_CONCEPT_OF/RELATED_TO/PART_OF/EXAMPLE_OF/DERIVED_FROM）的 KP
            connected_kp_ids = set()
            rels = db.execute(
                select(KnowledgeRelation).where(
                    KnowledgeRelation.version_id == version_id,
                    KnowledgeRelation.is_deleted == False,
                    KnowledgeRelation.source_type == "knowledge_point",
                    KnowledgeRelation.target_type == "knowledge_point",
                )
            ).scalars().all()
            for r in rels:
                connected_kp_ids.add(r.source_id)
                connected_kp_ids.add(r.target_id)
            all_kps = db.execute(
                select(KnowledgePoint).where(
                    KnowledgePoint.version_id == version_id,
                    KnowledgePoint.is_deleted == False,
                    KnowledgePoint.status.in_(["pending", "approved"]),
                )
            ).scalars().all()
            isolated = [k for k in all_kps if k.id not in connected_kp_ids][:limit]
            if not isolated:
                return {"ok": True, "data": {"fixed": 0, "remaining_isolated": 0}}
            course = db.get(Course, course_id)
            fixed = 0
            for kp in isolated:
                # 找同章节最相关的 KP：按 normalized_name 相似度
                candidates = [k for k in all_kps if k.id != kp.id and k.chapter_id == kp.chapter_id]
                if not candidates:
                    # 没有同章节的候选，用全局最相似的
                    candidates = [k for k in all_kps if k.id != kp.id][:30]
                if not candidates:
                    continue
                # 用 SequenceMatcher 排序取 top 1
                from difflib import SequenceMatcher
                best = max(
                    candidates,
                    key=lambda c: SequenceMatcher(None, kp.normalized_name, c.normalized_name).ratio(),
                )
                # 避免重复创建
                exists = db.execute(
                    select(KnowledgeRelation).where(
                        KnowledgeRelation.version_id == version_id,
                        KnowledgeRelation.source_id == kp.id,
                        KnowledgeRelation.target_id == best.id,
                        KnowledgeRelation.relation_type == "RELATED_TO",
                        KnowledgeRelation.is_deleted == False,
                    )
                ).scalars().first()
                if exists:
                    continue
                rel = KnowledgeRelation(
                    relation_code=next_code(db, course, "REL"),
                    course_id=course_id,
                    version_id=version_id,
                    source_type="knowledge_point",
                    source_id=kp.id,
                    source_code=kp.kp_code,
                    target_type="knowledge_point",
                    target_id=best.id,
                    target_code=best.kp_code,
                    relation_type="RELATED_TO",
                    description="agent 自动连接孤立节点",
                    confidence=0.7,
                    status="approved",
                    created_by_agent="teacher_agent",
                )
                db.add(rel)
                db.flush()
                # 给关系加证据：从 source KP 的证据链接取第一条
                src_ev = db.execute(
                    select(EvidenceLink).where(
                        EvidenceLink.entity_type == "knowledge_point",
                        EvidenceLink.entity_id == kp.id,
                        EvidenceLink.version_id == version_id,
                    )
                ).scalars().first()
                if src_ev:
                    db.add(EvidenceLink(
                        course_id=course_id,
                        version_id=version_id,
                        entity_type="relation",
                        entity_id=rel.id,
                        document_id=src_ev.document_id,
                        chunk_id=src_ev.chunk_id,
                        element_id=src_ev.element_id,
                        asset_id=src_ev.asset_id,
                        quote=src_ev.quote or f"{kp.name} 与 {best.name} 关联",
                        confidence=0.6,
                    ))
                fixed += 1
            db.commit()
            return {"ok": True, "data": {
                "fixed": fixed,
                "isolated_input": len(isolated),
                "remaining_isolated": len(all_kps) - connected_kp_ids.__len__() - fixed,
            }}

        if tool_name == "auto_merge_duplicates":
            from app.services.task_service import _apply_kp_merge
            threshold = float(args.get("threshold") or 0.85)
            limit = int(args.get("limit") or 100)
            kps = db.execute(
                select(KnowledgePoint).where(
                    KnowledgePoint.version_id == version_id,
                    KnowledgePoint.is_deleted == False,
                )
            ).scalars().all()
            from difflib import SequenceMatcher
            merged_count = 0
            pairs = []
            for i, left in enumerate(kps):
                for right in kps[i + 1:]:
                    if left.id == right.id:
                        continue
                    sim = SequenceMatcher(None, left.normalized_name, right.normalized_name).ratio()
                    if sim >= threshold:
                        pairs.append((sim, left, right))
            pairs.sort(key=lambda x: -x[0])
            pairs = pairs[:limit]
            for sim, left, right in pairs:
                # 重新读取，因为前面的合并可能改变了状态
                left = db.get(KnowledgePoint, left.id)
                right = db.get(KnowledgePoint, right.id)
                if not left or not right or left.is_deleted or right.is_deleted:
                    continue
                # 选 confidence 高的保留
                keep_kp, remove_kp = (left, right) if (left.confidence or 0) >= (right.confidence or 0) else (right, left)
                try:
                    _apply_kp_merge(db, keep_kp, remove_kp, f"agent 自动合并 (相似度={sim:.2f})")
                    merged_count += 1
                except Exception as e:
                    db.rollback()
                    # 跳过这一对继续
                    continue
            # 重新检查剩下的高相似候选
            kps = db.execute(
                select(KnowledgePoint).where(
                    KnowledgePoint.version_id == version_id,
                    KnowledgePoint.is_deleted == False,
                )
            ).scalars().all()
            remaining_pairs = []
            for i, left in enumerate(kps):
                for right in kps[i + 1:]:
                    sim = SequenceMatcher(None, left.normalized_name, right.normalized_name).ratio()
                    if sim >= threshold:
                        remaining_pairs.append({
                            "left_id": left.id, "left_name": left.name,
                            "right_id": right.id, "right_name": right.name,
                            "score": round(sim, 3),
                        })
            return {"ok": True, "data": {
                "merged": merged_count,
                "threshold": threshold,
                "remaining_candidates": len(remaining_pairs),
                "remaining_sample": remaining_pairs[:5],
            }}

        if tool_name == "backfill_relation_evidence":
            limit = int(args.get("limit") or 500)
            # 找出没有证据的非 CONTAINS 关系
            rels_no_ev = db.execute(
                select(KnowledgeRelation).where(
                    KnowledgeRelation.version_id == version_id,
                    KnowledgeRelation.is_deleted == False,
                    KnowledgeRelation.relation_type != "CONTAINS",
                )
            ).scalars().all()
            # 找出已有证据的关系 ID
            ev_rows = db.execute(
                select(EvidenceLink.entity_id).where(
                    EvidenceLink.entity_type == "relation",
                    EvidenceLink.version_id == version_id,
                )
            ).scalars().all()
            rels_with_ev = set(ev_rows)
            filled = 0
            for rel in rels_no_ev:
                if rel.id in rels_with_ev:
                    continue
                if filled >= limit:
                    break
                # 从源实体的第一条证据复制
                src_ev = db.execute(
                    select(EvidenceLink).where(
                        EvidenceLink.entity_type == rel.source_type,
                        EvidenceLink.entity_id == rel.source_id,
                        EvidenceLink.version_id == version_id,
                    )
                ).scalars().first()
                if src_ev:
                    db.add(EvidenceLink(
                        course_id=course_id,
                        version_id=version_id,
                        entity_type="relation",
                        entity_id=rel.id,
                        document_id=src_ev.document_id,
                        chunk_id=src_ev.chunk_id,
                        element_id=src_ev.element_id,
                        asset_id=src_ev.asset_id,
                        quote=src_ev.quote or "agent backfill",
                        confidence=0.6,
                    ))
                    filled += 1
            db.commit()
            return {"ok": True, "data": {
                "filled": filled,
                "remaining_without_evidence": len(rels_no_ev) - filled - len(rels_with_ev),
            }}

        return {"ok": False, "error": f"未知工具 {tool_name}"}
    except Exception as e:
        logger.exception("tool %s failed", tool_name)
        return {"ok": False, "error": str(e)[:500]}


def _format_tool_calls(tool_calls: Any) -> List[Dict[str, Any]]:
    """Convert OpenAI tool_calls into serializable dicts."""
    if not tool_calls:
        return []
    out = []
    for tc in tool_calls:
        fn = tc.function
        args = fn.arguments
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = {"raw": args}
        out.append({
            "id": tc.id,
            "name": fn.name,
            "arguments": args,
        })
    return out


async def run_adjust_agent(
    db: Session,
    course_id: int,
    version_id: int,
    user_message: str,
    model_config_id: Optional[int],
    requested_by: int,
    history: Optional[List[Dict[str, Any]]] = None,
    max_iter: int = 6,
) -> Dict[str, Any]:
    """Run one teacher → agent turn. Returns summary including all tool calls."""
    course = db.get(Course, course_id)
    agent_config = agent_config_service.resolve_config(db, agent_type="governance")

    # Build initial messages
    version = db.get(GraphVersion, version_id)
    governance_prompt = (
        agent_config.prompt_template
        .replace("{{course}}", course.course_name)
        .replace("{{version}}", version.version_code)
        .replace("{{request}}", user_message)
    )
    messages: List[Dict[str, Any]] = [
        {
            "role": "system",
            "content": "{}\n\n{}\n\n{}".format(
                agent_config.system_prompt,
                AGENT_SYSTEM_PROMPT,
                governance_prompt,
            ),
        },
        {"role": "system", "content": (
            f"当前课程：{course.course_name}（code={course.course_code}）。\n"
            f"当前操作图谱版本：{version.version_code}。"
        )},
    ]
    if history:
        for h in history[-10:]:
            messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": user_message})
    agent_config.usage_count += 1
    db.commit()

    resolved = resolve_config(db, "chat", model_config_id)
    client = OpenAICompatibleClient(resolved)

    tool_log: List[Dict[str, Any]] = []
    final_text = ""
    iteration = 0
    for iteration in range(max_iter):
        response = await client.complete(
            messages, db, requested_by, course_id, task_id=None,
            module_name="teacher_agent", tools=AGENT_TOOLS,
        )
        if response.tool_calls:
            tool_calls_data = _format_tool_calls(response.tool_calls)
            # Serialize tool_calls for the next API call
            serialized_tcs = []
            for tc in response.tool_calls:
                fn = tc.function
                args_str = fn.arguments
                if not isinstance(args_str, str):
                    args_str = json.dumps(args_str, ensure_ascii=False)
                serialized_tcs.append({
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": fn.name,
                        "arguments": args_str,
                    },
                })
            messages.append({
                "role": "assistant",
                "content": response.content or "",
                "tool_calls": serialized_tcs,
            })
            for tc_data in tool_calls_data:
                tool_result = _execute_tool(
                    db, tc_data["name"], tc_data["arguments"] or {},
                    version_id, course_id,
                )
                tool_log.append({
                    "name": tc_data["name"],
                    "arguments": tc_data["arguments"],
                    "result": tool_result,
                })
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc_data["id"],
                    "content": json.dumps(tool_result, ensure_ascii=False, default=str),
                })
        else:
            final_text = response.content or ""
            break

    return {
        "reply": final_text,
        "tool_log": tool_log,
        "iterations": iteration + 1,
    }
