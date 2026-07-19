from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.agent_config import AgentConfigOut
from app.services import agent_config_service


router = APIRouter()


@router.get("/introduction", response_model=AgentConfigOut)
def introduction(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return agent_config_service.to_out(agent_config_service.ensure_default_agent(db))
