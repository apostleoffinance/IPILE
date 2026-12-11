from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AssistantToolExecute(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_name: str = Field(min_length=1, max_length=80)
    arguments: dict[str, Any] = Field(default_factory=dict)


class AssistantToolResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_name: str
    status: Literal["success"]
    data: dict[str, Any]
    read_only: Literal[True] = True
    sources: list[str] = Field(default_factory=list)
