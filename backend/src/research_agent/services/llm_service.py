import asyncio
import logging
import os
from collections.abc import AsyncIterator
from datetime import datetime, UTC
from typing import Any

import httpx
import json
from ollama import (
    ChatResponse, 
    Message, 
)
from openai import (
    APIConnectionError, 
    APIError, 
    APITimeoutError, 
    AsyncOpenAI
)
from pydantic import ValidationError

from research_agent.config.settings import settings
from research_agent.services.errors import ChatFailure

logger = logging.getLogger(__name__)


class LLMService:
    """
    OpenAI互換API（Ollama / Strata）との非同期通信と障害分類を担当する。
    """

    def resolve_llm_config(
        model: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
    ) -> tuple[str, str, str]:
        """モデル名・ベースURL・APIキーを一元的に解決する。"""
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
            or "local-llm"
        )
        return resolved_model, resolved_base_url, resolved_api_key


    def _build_base_url(self) -> str:
        """
        設定された llm_host が /v1 で終わっていない場合でも自動補完する。

        Returns:
            str: 補完後のベースURL。
        """
        host = settings.llm_host.rstrip("/")
        return host if host.endswith("/v1") else f"{host}/v1"

    def _normalize_messages(
        self, 
        messages: list[Message | dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """
        ollama.Message または dict のリストを OpenAI 互換のメッセージ辞書へ変換し、/no_think を適用する。

        Args:
            messages: ollama.Message または dict のリスト。

        Returns:
            正規化された OpenAI 互換のメッセージ辞書のリスト。
        """
        normalized: list[dict[str, Any]] = []
        # 各メッセージを正規化してリストに追加
        for msg in messages:
            # メッセージが dict か Message かを判定して正規化
            if isinstance(msg, dict):
                item = dict(msg)
            else:
                item = msg.model_dump(exclude_none=True)
            # Tool Calling の arguments が dict の場合は OpenAI 仕様に合わせて JSON 文字列化
            if "tool_calls" in item and item["tool_calls"]:
                converted_calls = []
                # tool_calls が存在する場合は個別に処理
                for idx, tc in enumerate(item["tool_calls"]):
                    func = tc.get("function", {})
                    args = func.get("arguments", {})
                    # arguments が存在しない場合は空の dict を使用
                    if not isinstance(args, str):
                        args = json.dumps(args, ensure_ascii=False)
                    # arguments が dict の場合は JSON 文字列に変換済み
                    converted_calls.append(
                        {
                            "id": tc.get("id") or f"call_{idx}",
                            "type": "function",
                            "function": {
                                "name": func.get("name", ""),
                                "arguments": args,
                            },
                        }
                    )
                # 変換後の tool_calls を item に反映
                item["tool_calls"] = converted_calls
            # 正規化されたメッセージをリストに追加
            normalized.append(item)
        # Qwen3 系の思考モード抑制（think=False 相当）をシステムプロンプト末尾へ付与
        if normalized and normalized[0].get("role") == "system":
            content = normalized[0].get("content", "")
            if "/no_think" not in content:
                normalized[0]["content"] = f"{content}\n/no_think"
        # 
        return normalized

    def _map_options(
        self, 
        options: dict[str, object] | None
    ) -> dict[str, Any]:
        """
        Ollama 形式の options を OpenAI 互換パラメータへマッピングする。

        Args:
            options: Ollama 形式のオプション辞書。

        Returns:
            OpenAI 互換のパラメータ辞書。
        """
        # options をコピーしてデフォルト値を設定
        opts = dict(options or {})
        # Ollama のオプションを OpenAI 互換パラメータへマッピング
        mapped: dict[str, Any] = {
            "temperature": opts.pop("temperature", 0.2),
            "max_tokens": opts.pop("num_predict", opts.pop("max_tokens", 2048)),
        }
        # num_ctx 等が渡された場合は extra_body 経由でバックエンドへ透過させる
        if opts:
            mapped["extra_body"] = {"options": opts}
        return mapped

    def _to_chat_response(
        self, 
        completion: Any
    ) -> ChatResponse:
        """
        OpenAI の ChatCompletion を既存の ollama.ChatResponse 互換オブジェクトへ変換する。
        Args:
            completion: OpenAI の ChatCompletion オブジェクト。

        Returns:
            既存の ollama.ChatResponse 互換オブジェクト。
        """
        # OpenAI の ChatCompletion から最初の選択肢を取得
        choice = completion.choices[0]
        msg = choice.message
        # ツール呼び出し情報を初期化
        tool_calls = None
        if msg.tool_calls:
            tool_calls = []
            for tc in msg.tool_calls:
                raw_args = tc.function.arguments
                try:
                    parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                except json.JSONDecodeError:
                    parsed_args = {"raw": raw_args}
                # ツール呼び出し情報を追加
                tool_calls.append(
                    {
                        "function": {
                            "name": tc.function.name,
                            "arguments": parsed_args,
                        }
                    }
                )
        # ChatResponse オブジェクトを作成して返す
        return ChatResponse(
            model=completion.model,
            created_at=datetime.fromtimestamp(completion.created, UTC).isoformat(),
            done=True,
            done_reason=choice.finish_reason or "stop",
            prompt_eval_count=(
                completion.usage.prompt_tokens
                if completion.usage else None
            ),
            eval_count=(
                completion.usage.completion_tokens
                if completion.usage else None
            ),
            message=Message(
                role=msg.role or "assistant",
                content=msg.content or "",
                tool_calls=tool_calls,
            ),
        )

    async def chat(
        self, 
        messages: list[Message], 
        tools: list[dict[str, object]], 
        options: dict[str, object] | None = None
    ) -> Message:
        """
        LLMに対してチャットメッセージを送信し、応答を取得する。

        Args:
            messages (list[Message]): 送信するメッセージのリスト。
            tools (list[dict[str, object]]): 使用するツールのリスト。
            options (dict[str, object] | None): 追加のオプション。

        Returns:
            Message: LLMからの応答メッセージ。
        """
        return (await self.respond(messages, tools, options)).message


    async def respond(
        self,
        messages: list[Message],
        tools: list[dict[str, object]],
        options: dict[str, object] | None = None,
    ) -> ChatResponse:
        """
        LLMに対してメッセージを送信し、応答を取得する。

        Args:
            messages (list[Message]): 送信するメッセージのリスト。
            tools (list[dict[str, object]]): 使用するツールのリスト。
            options (dict[str, object] | None): 追加のオプション。

        Returns:
            ChatResponse: LLMからの応答。
        """
        try:
            logger.warning("LLM TOOLS=%s", tools)
            openai_messages = self._normalize_messages(messages)
            openai_params = self._map_options(options)
            # HTTPの各段階だけでなく、応答全体にも上限を設ける。
            async with (
                asyncio.timeout(settings.llm_timeout_seconds),
                AsyncOpenAI(
                    base_url=self._build_base_url(),
                    api_key=settings.llm_api_key or "local-llm",
                    timeout=settings.llm_timeout_seconds,
                ) as client,
            ):
                # リクエストの準備を行う。
                request_kwargs: dict[str, Any] = {
                    "model": settings.llm_model,
                    "messages": openai_messages,
                    **openai_params,
                }
                # ツールが指定されていれば、リクエストに追加
                if tools:
                    request_kwargs["tools"] = tools
                # オプションにtool_choiceが含まれていれば、リクエストに追加する
                if "tool_choice" in options:
                    request_kwargs["tool_choice"] = options["tool_choice"]
                # completionを作成してLLMにリクエストを送信
                completion = await client.chat.completions.create(**request_kwargs)
                # LLMからの応答をチャットレスポンスに変換
                response = self._to_chat_response(completion)
                # リクエストを送信する前に、ツールの情報をログに出力
                logger.warning("LLM RESPONSE=%s", response)
                return response
        except (TimeoutError, APITimeoutError, httpx.TimeoutException) as error:
            logger.warning("LLM request timed out")
            raise ChatFailure("llm_timeout", "LLMの応答がタイムアウトしました。", 504, True) from error
        except (APIConnectionError, APIError, httpx.HTTPError, ValidationError, TypeError, RuntimeError) as error:
            logger.error("LLM request failed (type=%s)", type(error).__name__)
            raise ChatFailure("llm_unavailable", "LLMに接続できませんでした。", 502, True) from error


    async def stream(
        self, 
        messages: list[Message], 
        tools: list[dict[str, object]], 
        options: dict[str, object] | None = {"include_usage": True}
    ) -> AsyncIterator[ChatResponse]:
        """
        LLMに対してメッセージを送信し、ストリーミングで応答を取得する。
        
        Args:
            messages (list[Message]): 送信するメッセージのリスト。
            tools (list[dict[str, object]]): 使用するツールのリスト。
            options (dict[str, object] | None): 追加のオプション。

        Yields:
            ChatResponse: LLMからの応答のチャンク。
        """
        try:
            # メッセージを正規化し、オプションをマッピングする。
            openai_messages = self._normalize_messages(messages)
            openai_params = self._map_options(options)
            # HTTPの各段階だけでなく、応答全体にも上限を設ける。
            async with (
                asyncio.timeout(settings.llm_timeout_seconds),
                AsyncOpenAI(
                    base_url=self._build_base_url(),
                    api_key=settings.llm_api_key or "local-llm",
                    timeout=settings.llm_timeout_seconds,
                ) as client,
            ):
                # リクエスト用のキーワード引数を構築する。
                request_kwargs: dict[str, Any] = {
                    "model": settings.llm_model,
                    "messages": openai_messages,
                    "stream": True,
                    **openai_params,
                }
                # ツールが指定されていれば、リクエストに含める。
                if tools:
                    request_kwargs["tools"] = tools
                # オプションにtool_choiceが含まれていれば、リクエストに追加する。
                if options and "tool_choice" in options:
                    request_kwargs["tool_choice"] = options["tool_choice"]
                # ツールが指定されていれば、リクエストに含める。
                stream_response = await client.chat.completions.create(**request_kwargs)
                async for chunk in stream_response:
                    # チャンクにchoicesが含まれていない場合はスキップする。
                    if not chunk.choices:
                        continue
                    choice = chunk.choices[0]
                    delta = choice.delta
                    done = choice.finish_reason is not None
                    # チャンクを処理し、必要に応じてChatResponseを生成する。
                    yield ChatResponse(
                        model=chunk.model,
                        created_at=datetime.fromtimestamp(chunk.created, UTC).isoformat(),
                        done=done,
                        done_reason=choice.finish_reason,
                        prompt_eval_count=(
                            chunk.usage.prompt_tokens
                            if getattr(chunk, "usage", None)
                            else None
                        ),
                        eval_count=(
                            chunk.usage.completion_tokens
                            if getattr(chunk, "usage", None)
                            else None
                        ),
                        message=Message(
                            role=delta.role or "assistant",
                            content=delta.content or "",
                        ),
                    )
        except (TimeoutError, APITimeoutError, httpx.TimeoutException) as error:
            logger.warning("LLM stream timed out")
            raise ChatFailure("llm_timeout", "LLMの応答がタイムアウトしました。", 504, True) from error
        except (APIConnectionError, APIError, httpx.HTTPError, ValidationError, TypeError, RuntimeError) as error:
            logger.error("LLM stream failed (type=%s)", type(error).__name__)
            raise ChatFailure("llm_unavailable", "LLMに接続できませんでした。", 502, True) from error
