from datetime import datetime
from typing import Any, Dict, List

from pydantic import BaseModel, ConfigDict, Field


class AgentConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system_prompt: str = Field(min_length=1)
    prompt_template: str = Field(min_length=1)


class AgentConfigOut(BaseModel):
    id: int
    code: str
    agent_type: str
    name: str
    description: str
    version: str
    system_prompt: str
    prompt_template: str
    capabilities: List[str]
    options: Dict[str, Any]
    is_builtin: bool
    is_default: bool
    is_active: bool
    usage_count: int
    created_at: datetime
    updated_at: datetime
