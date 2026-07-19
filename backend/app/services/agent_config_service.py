from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AgentConfig, BuildTask
from app.schemas.agent_config import AgentConfigCreate, AgentConfigOut, AgentConfigUpdate
from app.services.audit_service import audit
from app.utils.json import dumps, loads


DEFAULT_AGENT = {
    "code": "course-kg-builder",
    "name": "课程知识图谱构建智能体",
    "description": "解析课程资料，构建章节、知识点与知识关系，并提供质量检测、人工审核和图谱导出能力。",
    "version": "v1.0.0",
    "system_prompt": "你是课程知识图谱构建专家，需要输出可追溯、可审核的结构化结果。",
    "prompt_template": "请依据课程资料提取章节、知识点、关系和证据。课程：{{course}}。资料：{{content}}",
    "capabilities": ["文档解析", "知识点抽取", "关系构建", "质量检测", "RAG 对话", "图谱导出"],
    "options": {
        "chapter_confidence": 0.75,
        "fallback_chapter_confidence": 0.5,
        "knowledge_point_confidence": 0.68,
        "relation_confidence": 0.8,
        "sequence_relation_confidence": 0.55,
        "low_confidence_threshold": 0.6,
    },
}


def to_out(config: AgentConfig) -> AgentConfigOut:
    return AgentConfigOut(
        id=config.id,
        code=config.code,
        name=config.name,
        description=config.description,
        version=config.version,
        system_prompt=config.system_prompt,
        prompt_template=config.prompt_template,
        capabilities=loads(config.capabilities_json, []),
        options=loads(config.options_json, {}),
        is_default=config.is_default,
        is_active=config.is_active,
        usage_count=config.usage_count,
        created_at=config.created_at,
        updated_at=config.updated_at,
    )


def ensure_default_agent(db: Session) -> AgentConfig:
    config = db.execute(select(AgentConfig).where(AgentConfig.is_default.is_(True), AgentConfig.is_active.is_(True))).scalars().first()
    if config is not None:
        return config
    config = db.execute(select(AgentConfig).where(AgentConfig.code == DEFAULT_AGENT["code"])).scalar_one_or_none()
    if config is None:
        config = AgentConfig(
            code=DEFAULT_AGENT["code"],
            name=DEFAULT_AGENT["name"],
            description=DEFAULT_AGENT["description"],
            version=DEFAULT_AGENT["version"],
            system_prompt=DEFAULT_AGENT["system_prompt"],
            prompt_template=DEFAULT_AGENT["prompt_template"],
            capabilities_json=dumps(DEFAULT_AGENT["capabilities"]),
            options_json=dumps(DEFAULT_AGENT["options"]),
            is_default=True,
            is_active=True,
        )
        db.add(config)
    else:
        config.is_default = True
        config.is_active = True
    db.commit()
    db.refresh(config)
    return config


def list_configs(db: Session, active_only: bool = False) -> list[AgentConfigOut]:
    ensure_default_agent(db)
    stmt = select(AgentConfig).order_by(AgentConfig.is_default.desc(), AgentConfig.id.desc())
    if active_only:
        stmt = stmt.where(AgentConfig.is_active.is_(True))
    return [to_out(config) for config in db.execute(stmt).scalars().all()]


def get_config_or_404(db: Session, config_id: int) -> AgentConfig:
    config = db.get(AgentConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="AGENT_CONFIG_NOT_FOUND")
    return config


def resolve_config(db: Session, config_id: int = None) -> AgentConfig:
    if config_id is not None:
        config = get_config_or_404(db, config_id)
        if not config.is_active:
            raise HTTPException(status_code=422, detail="AGENT_CONFIG_DISABLED")
        return config
    return ensure_default_agent(db)


def create_config(db: Session, actor_id: int, payload: AgentConfigCreate) -> AgentConfigOut:
    if db.execute(select(AgentConfig).where(AgentConfig.code == payload.code)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="AGENT_CODE_EXISTS")
    if payload.is_default:
        for item in db.execute(select(AgentConfig)).scalars():
            item.is_default = False
    config = AgentConfig(
        code=payload.code,
        name=payload.name,
        description=payload.description,
        version=payload.version,
        system_prompt=payload.system_prompt,
        prompt_template=payload.prompt_template,
        capabilities_json=dumps(payload.capabilities),
        options_json=dumps(payload.options),
        is_default=payload.is_default,
        is_active=payload.is_active,
    )
    db.add(config)
    db.flush()
    audit(db, actor_id, "create_agent_config", entity_type="agent_config", entity_id=config.id, after={"code": config.code, "version": config.version})
    db.commit()
    db.refresh(config)
    return to_out(config)


def update_config(db: Session, actor_id: int, config: AgentConfig, payload: AgentConfigUpdate) -> AgentConfigOut:
    values = payload.model_dump(exclude_unset=True)
    capabilities = values.pop("capabilities", None)
    options = values.pop("options", None)
    if "code" in values and values["code"] != config.code:
        if db.execute(select(AgentConfig).where(AgentConfig.code == values["code"])).scalar_one_or_none():
            raise HTTPException(status_code=409, detail="AGENT_CODE_EXISTS")
    if values.get("is_default"):
        for item in db.execute(select(AgentConfig).where(AgentConfig.id != config.id)).scalars():
            item.is_default = False
    before = {"code": config.code, "name": config.name, "version": config.version, "is_active": config.is_active}
    for field, value in values.items():
        setattr(config, field, value)
    if capabilities is not None:
        config.capabilities_json = dumps(capabilities)
    if options is not None:
        config.options_json = dumps(options)
    audit(db, actor_id, "update_agent_config", entity_type="agent_config", entity_id=config.id, before=before, after=payload.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(config)
    return to_out(config)


def set_default(db: Session, actor_id: int, config: AgentConfig) -> AgentConfigOut:
    for item in db.execute(select(AgentConfig)).scalars():
        item.is_default = item.id == config.id
    config.is_active = True
    audit(db, actor_id, "set_default_agent_config", entity_type="agent_config", entity_id=config.id)
    db.commit()
    db.refresh(config)
    return to_out(config)


def delete_config(db: Session, actor_id: int, config: AgentConfig) -> None:
    usage = db.scalar(select(func.count(BuildTask.id)).where(BuildTask.agent_config_id == config.id)) or 0
    if usage:
        raise HTTPException(status_code=409, detail="AGENT_CONFIG_IN_USE")
    if config.is_default:
        raise HTTPException(status_code=409, detail="DEFAULT_AGENT_CONFIG_PROTECTED")
    audit(db, actor_id, "delete_agent_config", entity_type="agent_config", entity_id=config.id)
    db.delete(config)
    db.commit()
