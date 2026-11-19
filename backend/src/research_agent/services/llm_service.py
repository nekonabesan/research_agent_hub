import asyncio
import logging
from collections.abc import AsyncIterator

import httpx
from ollama import AsyncClient, ChatResponse, Message, RequestError, ResponseError
from pydantic import ValidationError

from research_agent.config.settings import settings
from research_agent.services.errors import ChatFailure

logger = logging.getLogger(__name__)


class LLMService:
    """Ollamaとの非同期通信と、利用者に公開する障害の分類を担当する。"""

    async def chat(
        self, messages: list[Message], 
        tools: list[dict[str, object]], 
        options: dict[str, object] | None = None
    ) -> Message:
        return (await self.respond(messages, tools, options)).message

    async def respond(
        self, messages: list[Message], 
        tools: list[dict[str, object]], 
        options: dict[str, object] | None = None
    ) -> ChatResponse:
        try:
            logger.warning("OLLAMA TOOLS=%s", tools)
            # HTTPの各段階だけでなく、応答全体にも上限を設ける。
            async with (
                asyncio.timeout(settings.llm_timeout_seconds),
                AsyncClient(host=settings.llm_host, timeout=settings.llm_timeout_seconds) as client,
            ):
                response = await client.chat(
                    model=settings.llm_model,
                    messages=messages,
                    tools=tools,
                    think=False,
                    options={"temperature": 0.2, "num_predict": 1024, **(options or {})},
                )
                logger.warning("OLLAMA RESPONSE=%s", response)
            if not isinstance(response, ChatResponse):
                raise TypeError("Ollama returned a stream for a non-streaming request")
            return response
        except (TimeoutError, httpx.TimeoutException) as error:
            logger.warning("Ollama request timed out")
            raise ChatFailure("llm_timeout", "LLMの応答がタイムアウトしました。", 504, True) from error
        except (httpx.HTTPError, RequestError, ResponseError, ValidationError, TypeError, RuntimeError) as error:
            # 例外文には接続先やプロンプトが含まれる可能性がある。
            logger.error("Ollama request failed (type=%s)", type(error).__name__)
            raise ChatFailure("llm_unavailable", "LLMに接続できませんでした。", 502, True) from error

    async def stream(
        self, messages: list[Message], tools: list[dict[str, object]], options: dict[str, object] | None = None
    ) -> AsyncIterator[ChatResponse]:
        try:
            async with (
                asyncio.timeout(settings.llm_timeout_seconds),
                AsyncClient(host=settings.llm_host, timeout=settings.llm_timeout_seconds) as client,
            ):
                response = await client.chat(
                    model=settings.llm_model,
                    messages=messages,
                    tools=tools,
                    think=False,
                    options={"temperature": 0.2, "num_predict": 1024, **(options or {})},
                    stream=True,
                )
                if isinstance(response, ChatResponse):
                    raise TypeError("Ollama returned a non-streaming response")
                async for chunk in response:
                    yield chunk
        except (TimeoutError, httpx.TimeoutException) as error:
            logger.warning("Ollama stream timed out")
            raise ChatFailure("llm_timeout", "LLMの応答がタイムアウトしました。", 504, True) from error
        except (httpx.HTTPError, RequestError, ResponseError, ValidationError, TypeError, RuntimeError) as error:
            logger.error("Ollama stream failed (type=%s)", type(error).__name__)
            raise ChatFailure("llm_unavailable", "LLMに接続できませんでした。", 502, True) from error
