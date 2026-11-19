from typing import Any
from pydantic import BaseModel, ConfigDict, Field

class ToolDefinition(BaseModel):
    """MCPから取得したツール定義。"""
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1)
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=dict)

class ToolResponse(BaseModel):
    """MCPツール実行結果。"""
    model_config = ConfigDict(extra="allow")
    tool_name: str = Field(min_length=1)
    content: dict[str, Any] = Field(default_factory=dict)

class ToolDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    description: str = ""
    input_schema: dict[str, Any] = Field(
        default_factory=dict,
    )

class ToolResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    tool_name: str
    content: dict[str, Any] = Field(
        default_factory=dict,
    )
