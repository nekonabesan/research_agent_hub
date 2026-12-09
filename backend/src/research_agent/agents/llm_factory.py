import logging
import os
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from research_agent.config.settings import settings

logger = logging.getLogger(__name__)


def _build_v1_base_url() -> str:
    """settings.llm_host が /v1 で終わっていない場合に自動補完する。"""
    host = settings.llm_host.rstrip("/")
    return host if host.endswith("/v1") else f"{host}/v1"


def create_llm(
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    temperature: float = 0.0
) -> BaseChatModel:
    """
    既存の LLMService と同じ接続設定（OpenAI互換API: Ollama / Strata）を用いて
    LangGraph / LangChain 用の BaseChatModel を生成する。
    """
    resolved_model = model or settings.llm_model
    resolved_host = (base_url or settings.llm_host).rstrip("/")
    resolved_base_url = (
        resolved_host if resolved_host.endswith("/v1") else f"{resolved_host}/v1"
    )

    resolved_api_key = (
        api_key
        or settings.llm_api_key
        or os.getenv("LLM_API_KEY")
        or os.getenv("API_KEY")
        or "ollama"
    )

    extra_body: dict[str, object] = {}
    if "qwen3" in resolved_model.lower():
        extra_body["chat_template_kwargs"] = {"enable_thinking": False}

    logger.info(
        "Initializing ChatOpenAI for local LLM: model=%s, base_url=%s",
        resolved_model,
        resolved_base_url,
    )

    return ChatOpenAI(
        model=resolved_model,
        base_url=resolved_base_url,
        api_key=resolved_api_key,
        temperature=temperature,
        max_tokens=4096,
        extra_body=extra_body or None,
        stream_chunk_timeout=settings.llm_timeout_seconds
    )
