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


class AssistantHistoryTurn(BaseModel):
    """Client-carried conversational context; never an authorization source."""

    model_config = ConfigDict(extra="forbid")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4_000)


class AssistantMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=4_000)
    history: list[AssistantHistoryTurn] = Field(default_factory=list, max_length=12)


class AssistantToolTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_name: str
    status: Literal["success", "rejected"]


class AssistantMessageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str
    provider: str
    model: str
    tool_calls: list[AssistantToolTrace] = Field(default_factory=list)
    read_only: Literal[True] = True
    turns: int = Field(ge=1, le=5)
