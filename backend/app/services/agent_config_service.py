from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AgentConfig
from app.schemas.agent_config import AgentConfigOut, AgentConfigUpdate
from app.services.audit_service import audit
from app.utils.json import dumps, loads


BUILTIN_AGENTS = (
    {
        "code": "course-kg-builder",
        "agent_type": "build",
        "name": "课程图谱构建智能体",
        "description": "解析课程资料，抽取章节、知识点、关系与证据，生成可审核、可追溯的课程知识图谱。",
        "version": "v1.1.0",
        "system_prompt": "你是课程知识图谱构建专家，需要输出可追溯、可审核的结构化结果。",
        "prompt_template": "请依据课程资料提取章节、知识点、关系和证据。课程：{{course}}。资料：{{content}}",
        "capabilities": ["文档解析", "章节识别", "知识点抽取", "关系构建", "质量校验", "证据追溯"],
        "options": {
            "chapter_confidence": 0.75,
            "fallback_chapter_confidence": 0.5,
            "knowledge_point_confidence": 0.68,
            "relation_confidence": 0.8,
            "sequence_relation_confidence": 0.55,
            "low_confidence_threshold": 0.6,
            "llm_concurrency": 16,
        },
        "is_default": True,
    },
    {
        "code": "course-rag-chat",
        "agent_type": "chat",
        "name": "课程对话智能体",
        "description": "围绕课程资料进行检索增强问答，结合原文证据回答问题，并支持上下文连续追问。",
        "version": "v1.0.0",
        "system_prompt": "你是严谨的课程知识助手。优先依据课程资料回答；资料不足时明确说明，不编造事实。",
        "prompt_template": "课程：{{course}}\n问题：{{question}}\n检索资料：\n{{context}}\n请给出清晰、准确并可追溯的回答。",
        "capabilities": ["课程问答", "RAG 检索", "证据引用", "上下文追问", "知识点解释"],
        "options": {
            "top_k": 5,
            "cite_evidence": True,
            "max_context_chunks": 8,
            "temperature": 0.2,
        },
        "is_default": False,
    },
    {
        "code": "course-graph-governor",
        "agent_type": "governance",
        "name": "图谱治理智能体",
        "description": "检测并治理重复知识点、孤立节点、疑似环路、缺失证据与低置信关系，支持自动迭代修复。",
        "version": "v1.0.0",
        "system_prompt": """你是课程知识图谱治理智能体。先检索和确认目标，再调用工具修复图谱；不得猜测实体 ID。优先处理高风险问题、疑似环路、孤立节点、重复知识点和缺失证据。每轮操作后核对结果，并用简短文字总结变更。""",
        "prompt_template": "课程：{{course}}\n图谱版本：{{version}}\n治理请求：{{request}}\n请分析问题、调用合适工具完成治理，并汇总处理结果。",
        "capabilities": ["重复消歧", "孤立节点连接", "疑似环路检测", "关系证据补齐", "低置信治理", "自动迭代修复"],
        "options": {
            "target_issue_count": 9,
            "max_repair_rounds": 8,
            "repair_concurrency": 16,
            "duplicate_threshold": 0.85,
            "require_evidence": True,
        },
        "is_default": False,
    },
)

AGENT_TYPES = {item["agent_type"] for item in BUILTIN_AGENTS}


def to_out(config: AgentConfig) -> AgentConfigOut:
    return AgentConfigOut(
        id=config.id,
        code=config.code,
        agent_type=config.agent_type,
        name=config.name,
        description=config.description,
        version=config.version,
        system_prompt=config.system_prompt,
        prompt_template=config.prompt_template,
        capabilities=loads(config.capabilities_json, []),
        options=loads(config.options_json, {}),
        is_builtin=config.is_builtin,
        is_default=config.is_default,
        is_active=config.is_active,
        usage_count=config.usage_count,
        created_at=config.created_at,
        updated_at=config.updated_at,
    )


def ensure_builtin_agents(db: Session) -> list[AgentConfig]:
    """Upsert system-owned metadata while preserving admin-edited prompts."""
    agents: list[AgentConfig] = []
    changed = False
    for definition in BUILTIN_AGENTS:
        config = db.execute(
            select(AgentConfig).where(AgentConfig.code == definition["code"])
        ).scalar_one_or_none()
        if config is None:
            config = AgentConfig(
                code=definition["code"],
                agent_type=definition["agent_type"],
                name=definition["name"],
                description=definition["description"],
                version=definition["version"],
                system_prompt=definition["system_prompt"],
                prompt_template=definition["prompt_template"],
                capabilities_json=dumps(definition["capabilities"]),
                options_json=dumps(definition["options"]),
                is_builtin=True,
                is_default=definition["is_default"],
                is_active=True,
            )
            db.add(config)
            changed = True
        else:
            # These fields describe the deployed agent and are system-owned.
            config.agent_type = definition["agent_type"]
            config.name = definition["name"]
            config.description = definition["description"]
            config.version = definition["version"]
            config.capabilities_json = dumps(definition["capabilities"])
            config.options_json = dumps(definition["options"])
            config.is_builtin = True
            config.is_default = definition["is_default"]
            config.is_active = True
            changed = True
        agents.append(config)
    if changed:
        db.commit()
        for config in agents:
            db.refresh(config)
    return agents


def ensure_default_agent(db: Session) -> AgentConfig:
    return resolve_config(db, agent_type="build")


def list_configs(
    db: Session,
    active_only: bool = False,
    agent_type: str | None = None,
) -> list[AgentConfigOut]:
    ensure_builtin_agents(db)
    if agent_type is not None and agent_type not in AGENT_TYPES:
        raise HTTPException(status_code=422, detail="INVALID_AGENT_TYPE")
    stmt = select(AgentConfig).order_by(AgentConfig.id.asc())
    if active_only:
        stmt = stmt.where(AgentConfig.is_active.is_(True))
    if agent_type is not None:
        stmt = stmt.where(AgentConfig.agent_type == agent_type)
    return [to_out(config) for config in db.execute(stmt).scalars().all()]


def get_config_or_404(db: Session, config_id: int) -> AgentConfig:
    ensure_builtin_agents(db)
    config = db.get(AgentConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="AGENT_CONFIG_NOT_FOUND")
    return config


def resolve_config(
    db: Session,
    config_id: int | None = None,
    agent_type: str = "build",
) -> AgentConfig:
    ensure_builtin_agents(db)
    if config_id is not None:
        config = get_config_or_404(db, config_id)
        if not config.is_active:
            raise HTTPException(status_code=422, detail="AGENT_CONFIG_DISABLED")
        if config.agent_type != agent_type:
            raise HTTPException(status_code=422, detail="AGENT_TYPE_MISMATCH")
        return config
    config = db.execute(
        select(AgentConfig).where(
            AgentConfig.agent_type == agent_type,
            AgentConfig.is_active.is_(True),
        )
    ).scalars().first()
    if config is None:
        raise HTTPException(status_code=404, detail="AGENT_CONFIG_NOT_FOUND")
    return config


def update_config(
    db: Session,
    actor_id: int,
    config: AgentConfig,
    payload: AgentConfigUpdate,
) -> AgentConfigOut:
    before = {
        "system_prompt": config.system_prompt,
        "prompt_template": config.prompt_template,
    }
    config.system_prompt = payload.system_prompt
    config.prompt_template = payload.prompt_template
    audit(
        db,
        actor_id,
        "update_agent_prompt",
        entity_type="agent_config",
        entity_id=config.id,
        before=before,
        after=payload.model_dump(),
    )
    db.commit()
    db.refresh(config)
    return to_out(config)
