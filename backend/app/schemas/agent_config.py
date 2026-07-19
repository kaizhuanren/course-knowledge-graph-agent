from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class AgentConfigCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=128)
    description: str = Field(min_length=1)
    version: str = Field(default="v1.0.0", max_length=32)
    system_prompt: str = Field(default="")
    prompt_template: str = Field(default="")
    capabilities: List[str] = Field(default_factory=list)
    options: Dict[str, Any] = Field(default_factory=dict)
    is_default: bool = False
    is_active: bool = True


class AgentConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Optional[str] = Field(default=None, min_length=2, max_length=64)
    name: Optional[str] = Field(default=None, min_length=2, max_length=128)
    description: Optional[str] = None
    version: Optional[str] = Field(default=None, max_length=32)
    system_prompt: Optional[str] = None
    prompt_template: Optional[str] = None
    capabilities: Optional[List[str]] = None
    options: Optional[Dict[str, Any]] = None
    is_default: Optional[bool] = None
    is_active: Optional[bool] = None


class AgentConfigOut(BaseModel):
    id: int
    code: str
    name: str
    description: str
    version: str
    system_prompt: str
    prompt_template: str
    capabilities: List[str]
    options: Dict[str, Any]
    is_default: bool
    is_active: bool
    usage_count: int
    created_at: datetime
    updated_at: datetime
