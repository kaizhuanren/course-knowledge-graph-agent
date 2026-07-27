from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_api_key, encrypt_api_key, mask_secret
from app.db.models import LLMConfig
from app.schemas.config import LLMConfigCreate, LLMConfigOut, LLMConfigUpdate


def to_llm_out(config: LLMConfig) -> LLMConfigOut:
    data = LLMConfigOut.model_validate(config)
    data.api_key_masked = mask_secret(decrypt_api_key(config.api_key_encrypted or ""))
    return data


def list_configs(db: Session, capability=None):
    stmt = select(LLMConfig).order_by(LLMConfig.id.desc())
    if capability:
        stmt = stmt.where(LLMConfig.capability == capability)
    return db.execute(stmt).scalars().all()


def create_config(db: Session, payload: LLMConfigCreate) -> LLMConfig:
    if payload.is_default:
        for item in db.execute(select(LLMConfig).where(LLMConfig.capability == payload.capability)).scalars():
            item.is_default = False
    config = LLMConfig(
        provider=payload.provider,
        capability=payload.capability,
        model_name=payload.model_name,
        base_url=payload.base_url,
        api_key_encrypted=encrypt_api_key(payload.api_key or ""),
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
        is_default=payload.is_default,
        is_active=payload.is_active,
    )
    db.add(config)
    db.commit()
    db.refresh(config)
    return config


def update_config(db: Session, config: LLMConfig, payload: LLMConfigUpdate) -> LLMConfig:
    values = payload.model_dump(exclude_unset=True)
    api_key = values.pop("api_key", None)
    for field, value in values.items():
        setattr(config, field, value)
    if api_key is not None:
        config.api_key_encrypted = encrypt_api_key(api_key)
    if config.is_default:
        for item in db.execute(select(LLMConfig).where(LLMConfig.capability == config.capability, LLMConfig.id != config.id)).scalars():
            item.is_default = False
    db.commit()
    db.refresh(config)
    return config


def set_default_config(db: Session, config: LLMConfig) -> LLMConfig:
    for item in db.execute(select(LLMConfig).where(LLMConfig.capability == config.capability)).scalars():
        item.is_default = item.id == config.id
    db.commit()
    db.refresh(config)
    return config


def seed_default_llm_configs(db: Session) -> int:
    created = 0
    if settings.qwen_api_key:
        existing_qwen = {
            row.capability
            for row in db.execute(
                select(LLMConfig.capability).where(LLMConfig.provider == "qwen")
            ).all()
        }
        defaults = [
            ("chat", settings.qwen_chat_model),
            ("embedding", settings.qwen_embedding_model),
            ("vision", settings.qwen_vision_model),
        ]
        for capability, model_name in defaults:
            if capability in existing_qwen:
                continue
            db.add(LLMConfig(
                provider="qwen",
                capability=capability,
                model_name=model_name,
                base_url=settings.qwen_base_url,
                api_key_encrypted=encrypt_api_key(settings.qwen_api_key),
                temperature=0.2,
                max_tokens=4096,
                is_default=capability != "chat" or not settings.deepseek_api_key,
                is_active=True,
            ))
            created += 1

    if settings.deepseek_api_key:
        deepseek = db.execute(
            select(LLMConfig).where(
                LLMConfig.provider == "deepseek",
                LLMConfig.capability == "chat",
                LLMConfig.model_name == settings.deepseek_chat_model,
            )
        ).scalars().first()
        if deepseek is None:
            deepseek = LLMConfig(
                provider="deepseek",
                capability="chat",
                model_name=settings.deepseek_chat_model,
                base_url=settings.deepseek_base_url,
                api_key_encrypted=encrypt_api_key(settings.deepseek_api_key),
                temperature=0.2,
                max_tokens=4096,
                is_default=True,
                is_active=True,
            )
            db.add(deepseek)
            created += 1
        else:
            deepseek.is_active = True
            deepseek.is_default = True
        for config in db.execute(
            select(LLMConfig).where(
                LLMConfig.capability == "chat",
                LLMConfig.id != deepseek.id,
            )
        ).scalars():
            config.is_default = False

    if created or db.dirty:
        db.commit()
    return created
