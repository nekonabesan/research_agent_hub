import logging
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from research_agent.config.settings import settings

logger = logging.getLogger(__name__)


def _build_v1_base_url() -> str:
    """settings.llm_host が /v1 で終わっていない場合に自動補完する。"""
    host = settings.llm_host.rstrip("/")
    return host if host.endswith("/v1") else f"{host}/v1"


def create_llm(temperature: float = 0.0) -> BaseChatModel:
    """
    既存の LLMService と同じ接続設定（OpenAI互換API: Ollama / Strata）を用いて
    LangGraph / LangChain 用の BaseChatModel を生成する。
    """
    base_url = _build_v1_base_url()
    logger.info(
        "Initializing ChatOpenAI for local LLM: model=%s, base_url=%s",
        settings.llm_model,
        base_url,
    )

    return ChatOpenAI(
        model=settings.llm_model,
        base_url=base_url,
        api_key="local-llm",
        temperature=temperature,
        timeout=settings.llm_timeout_seconds,
        # Qwen3系の思考モード抑制やOllamaオプションが必要な場合の透過設定
        extra_body={
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )
