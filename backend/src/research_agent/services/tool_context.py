import hashlib
import json
import logging
import uuid

from ollama import Message
from redis.asyncio import Redis
from redis.exceptions import RedisError

from research_agent.config.settings import settings
from research_agent.models.openai_chat import ChatMessage, ToolCall
from research_agent.services.errors import ChatFailure

logger = logging.getLogger(__name__)
CONTEXT_TTL_SECONDS = 3600


def _fingerprint(messages: list[ChatMessage]) -> str:
    data = [message.model_dump(exclude_none=True) for message in messages]
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class ToolContextStore:
    """Keep internal MCP results across client-owned tool calls without exposing them as API messages."""

    async def save(self, prefix: list[ChatMessage], calls: list[ToolCall], messages: list[Message]) -> None:
        token = calls[0].id.split("_")[1]
        payload = {
            "prefix": _fingerprint(prefix),
            "calls": [call.model_dump() for call in calls],
            "messages": [message.model_dump(exclude_none=True) for message in messages],
        }
        try:
            async with Redis.from_url(settings.redis_url, decode_responses=True) as redis:
                await redis.set(f"chat-tool-context:{token}", json.dumps(payload), ex=CONTEXT_TTL_SECONDS)
        except RedisError as error:
            logger.error("Could not save tool context (%s)", type(error).__name__)
            raise ChatFailure("context_unavailable", "会話状態を保存できませんでした。", 503, True) from error

    async def load(self, prefix: list[ChatMessage], calls: list[ToolCall]) -> list[Message]:
        token = calls[0].id.split("_")[1]
        if any(call.id.split("_")[1] != token for call in calls):
            raise ChatFailure("invalid_tool_history", "ツール呼び出し履歴が不正です。", 400, False)
        try:
            async with Redis.from_url(settings.redis_url, decode_responses=True) as redis:
                raw = await redis.get(f"chat-tool-context:{token}")
        except RedisError as error:
            logger.error("Could not load tool context (%s)", type(error).__name__)
            raise ChatFailure("context_unavailable", "会話状態を取得できませんでした。", 503, True) from error
        if raw is None:
            raise ChatFailure("context_expired", "ツール呼び出しの会話状態が期限切れです。", 400, False)
        try:
            payload = json.loads(raw)
            if payload["prefix"] != _fingerprint(prefix) or payload["calls"] != [
                call.model_dump() for call in calls
            ]:
                raise ValueError("tool history does not match")
            return [Message.model_validate(message) for message in payload["messages"]]
        except (ValueError, KeyError, TypeError) as error:
            raise ChatFailure("invalid_tool_history", "ツール呼び出し履歴が不正です。", 400, False) from error


def context_token() -> str:
    return f"r{uuid.uuid4().hex}"
