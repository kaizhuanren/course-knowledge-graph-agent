from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.db.models import User
from app.db.session import get_db
from app.schemas.agent_config import AgentConfigCreate, AgentConfigOut, AgentConfigUpdate
from app.services import agent_config_service


router = APIRouter()


@router.get("", response_model=list[AgentConfigOut])
def list_configs(active_only: bool = False, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return agent_config_service.list_configs(db, active_only)


@router.post("", response_model=AgentConfigOut)
def create_config(payload: AgentConfigCreate, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    return agent_config_service.create_config(db, current_user.id, payload)


@router.get("/{config_id}", response_model=AgentConfigOut)
def get_config(config_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return agent_config_service.to_out(agent_config_service.get_config_or_404(db, config_id))


@router.put("/{config_id}", response_model=AgentConfigOut)
def update_config(config_id: int, payload: AgentConfigUpdate, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    return agent_config_service.update_config(db, current_user.id, agent_config_service.get_config_or_404(db, config_id), payload)


@router.delete("/{config_id}")
def delete_config(config_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    agent_config_service.delete_config(db, current_user.id, agent_config_service.get_config_or_404(db, config_id))
    return {"message": "ok"}


@router.post("/{config_id}/set-default", response_model=AgentConfigOut)
def set_default(config_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_admin)):
    return agent_config_service.set_default(db, current_user.id, agent_config_service.get_config_or_404(db, config_id))
