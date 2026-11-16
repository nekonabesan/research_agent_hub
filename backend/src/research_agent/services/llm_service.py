import asyncio
import logging

import httpx
from ollama import AsyncClient, ChatResponse, Message

from research_agent.config.settings import settings
from research_agent.services.errors import ChatFailure

logger = logging.getLogger(__name__)


class LLMService:
    """Ollamaとの非同期通信と、利用者に公開する障害の分類を担当する。"""

    def __init__(self) -> None:
        self.client = AsyncClient(host=settings.llm_host, timeout=settings.llm_timeout_seconds)

    async def chat(self, messages: list[Message], tools: list[dict[str, object]]) -> Message:
        try:
            # HTTPの各段階だけでなく、応答全体にも上限を設ける。
            async with asyncio.timeout(settings.llm_timeout_seconds):
                response: ChatResponse = await self.client.chat(
                    model=settings.llm_model,
                    messages=messages,
                    tools=tools,
                    think=False,
                    options={"temperature": 0.2, "num_predict": 1024},
                )
            return response.message
        except (TimeoutError, httpx.TimeoutException) as error:
            logger.warning("Ollama request timed out")
            raise ChatFailure("llm_timeout", "LLMの応答がタイムアウトしました。", 504, True) from error
        except Exception as error:
            # 例外文には接続先やプロンプトが含まれる可能性がある。
            logger.error("Ollama request failed (type=%s)", type(error).__name__)
            raise ChatFailure("llm_unavailable", "LLMに接続できませんでした。", 502, True) from error
