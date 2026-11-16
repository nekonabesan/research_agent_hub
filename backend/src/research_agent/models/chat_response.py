from typing import Literal

from pydantic import BaseModel


class ChatError(BaseModel):
    code: str
    message: str
    retryable: bool


class ChatResponse(BaseModel):
    response: str
    status: Literal["success", "error"] = "success"
    error: ChatError | None = None