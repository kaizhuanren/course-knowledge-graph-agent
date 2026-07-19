from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.db.models import LLMConfig, User
from app.db.session import get_db
from app.integrations.llm.client import OpenAICompatibleClient, resolve_config
from app.schemas.config import LLMConfigCreate, LLMConfigOut, LLMConfigUpdate
from app.services import config_service


router = APIRouter()


@router.get("", response_model=list[LLMConfigOut])
def list_configs(capability: Optional[str] = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return [config_service.to_llm_out(item) for item in config_service.list_configs(db, capability)]


@router.post("", response_model=LLMConfigOut)
def create_config(payload: LLMConfigCreate, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    return config_service.to_llm_out(config_service.create_config(db, payload))


@router.get("/{config_id}", response_model=LLMConfigOut)
def get_config(config_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    config = db.get(LLMConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="LLM_CONFIG_NOT_FOUND")
    return config_service.to_llm_out(config)


@router.put("/{config_id}", response_model=LLMConfigOut)
def update_config(config_id: int, payload: LLMConfigUpdate, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    config = db.get(LLMConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="LLM_CONFIG_NOT_FOUND")
    return config_service.to_llm_out(config_service.update_config(db, config, payload))


@router.delete("/{config_id}")
def delete_config(config_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    config = db.get(LLMConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="LLM_CONFIG_NOT_FOUND")
    db.delete(config)
    db.commit()
    return {"message": "ok"}


@router.post("/{config_id}/set-default", response_model=LLMConfigOut)
def set_default(config_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    config = db.get(LLMConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="LLM_CONFIG_NOT_FOUND")
    return config_service.to_llm_out(config_service.set_default_config(db, config))


@router.post("/{config_id}/test")
async def test_config(config_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    config = db.get(LLMConfig, config_id)
    if config is None:
        raise HTTPException(status_code=404, detail="LLM_CONFIG_NOT_FOUND")
    resolved = resolve_config(db, config.capability, config.id)
    client = OpenAICompatibleClient(resolved)
    try:
        if config.capability == "embedding":
            vectors = await client.embed(["ping"], db, current_user.id, module_name="llm_config_test")
            return {
                "ok": True,
                "message": "Embedding 模型连接成功",
                "provider": config.provider,
                "model_name": config.model_name,
                "dimensions": len(vectors[0]) if vectors else 0,
            }
        result = await client.complete(
            [{"role": "user", "content": "ping"}],
            db,
            current_user.id,
            module_name="llm_config_test",
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail="LLM_CONNECTION_FAILED") from exc
    return {
        "ok": True,
        "message": "模型连接成功",
        "provider": config.provider,
        "model_name": config.model_name,
        "preview": result.content[:80],
    }
