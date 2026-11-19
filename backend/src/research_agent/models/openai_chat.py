import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FunctionCall(StrictModel):
    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    arguments: str

    @model_validator(mode="after")
    def validate_arguments(self) -> "FunctionCall":
        try:
            arguments = json.loads(self.arguments)
        except ValueError as error:
            raise ValueError("tool arguments must be a JSON object") from error
        if not isinstance(arguments, dict):
            raise ValueError("tool arguments must be a JSON object")
        return self


class ToolCall(StrictModel):
    id: str = Field(min_length=1)
    type: Literal["function"]
    function: FunctionCall


class TextPart(StrictModel):
    type: Literal["text"]
    text: str


class ChatMessage(StrictModel):
    role: Literal["system", "developer", "user", "assistant", "tool"]
    content: str | list[TextPart] | None = None
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None
    name: str | None = None

    @model_validator(mode="after")
    def validate_message(self) -> "ChatMessage":
        if self.name is not None:
            raise ValueError("message name is not supported")
        if self.role == "tool":
            if not self.tool_call_id or not isinstance(self.content, str) or self.tool_calls:
                raise ValueError("tool messages require tool_call_id and string content")
        elif self.tool_call_id is not None:
            raise ValueError("tool_call_id is only valid for tool messages")
        if self.tool_calls and self.role != "assistant":
            raise ValueError("tool_calls are only valid for assistant messages")
        if self.role != "assistant" and self.content is None:
            raise ValueError("content is required")
        if self.role == "assistant" and self.content is None and not self.tool_calls:
            raise ValueError("assistant messages require content or tool_calls")
        return self


class FunctionDefinition(StrictModel):
    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    description: str | None = None
    parameters: dict[str, object] | None = None
    strict: bool | None = None

    @model_validator(mode="after")
    def validate_strict(self) -> "FunctionDefinition":
        if self.strict:
            raise ValueError("strict function schemas are not supported")
        return self


class ToolDefinition(StrictModel):
    type: Literal["function"]
    function: FunctionDefinition


class NamedFunction(StrictModel):
    name: str


class NamedToolChoice(StrictModel):
    type: Literal["function"]
    function: NamedFunction


class StreamOptions(StrictModel):
    include_usage: bool = False


class ChatCompletionRequest(StrictModel):
    model: str
    messages: list[ChatMessage] = Field(min_length=1)
    stream: bool = False
    stream_options: StreamOptions | None = None
    tools: list[ToolDefinition] | None = None
    tool_choice: Literal["none", "auto", "required"] | NamedToolChoice | None = None
    parallel_tool_calls: bool = True
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, ge=0, le=1)
    max_tokens: int | None = Field(default=None, gt=0)
    max_completion_tokens: int | None = Field(default=None, gt=0)
    stop: str | list[str] | None = None
    seed: int | None = None
    n: Literal[1] = 1

    @model_validator(mode="after")
    def validate_request(self) -> "ChatCompletionRequest":
        if self.max_tokens is not None and self.max_completion_tokens is not None:
            raise ValueError("specify only one of max_tokens and max_completion_tokens")
        if self.stream_options and not self.stream:
            raise ValueError("stream_options requires stream=true")
        names = [tool.function.name for tool in self.tools or []]
        if len(set(names)) != len(names):
            raise ValueError("tool names must be unique")
        if "websearch" in names:
            raise ValueError("websearch is reserved for the internal search tool")
        if self.tool_choice == "required" and not names:
            raise ValueError("tool_choice required needs at least one client tool")
        if isinstance(self.tool_choice, NamedToolChoice) and self.tool_choice.function.name not in names:
            raise ValueError("tool_choice names an undeclared tool")
        return self
