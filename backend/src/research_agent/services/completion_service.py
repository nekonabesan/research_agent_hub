import json
import uuid
import logging

logger = logging.getLogger(__name__)
from collections.abc import AsyncGenerator, AsyncIterator
from dataclasses import dataclass
from typing import Literal

from ollama import ChatResponse, Message

from research_agent.config.settings import settings
from research_agent.services.chat_service import SYSTEM_PROMPT
from research_agent.models.openai_chat import (
    ChatCompletionRequest,
    FunctionCall,
    NamedToolChoice,
    ToolCall,
    ChatMessage,
)
from research_agent.services.errors import ChatFailure
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService
from research_agent.services.tool_context import ToolContextStore, context_token


@dataclass
class CompletionEvent:
    kind: Literal["content", "tools", "finish"]
    content: str = ""
    calls: list[ToolCall] | None = None
    usage: dict[str, int] | None = None


class CompletionService:
    def __init__(
        self,
        llm: LLMService,
        mcp: MCPService,
        contexts: ToolContextStore,
    ) -> None:
        self.llm = llm
        self.mcp = mcp
        self.contexts = contexts

    async def _messages(
        self,
        history: list[ChatMessage],
    ) -> list[Message]:
        """
        指定されたチャット履歴から初期メッセージのリストを生成する。

        Args:
            history (list[ChatMessage]): チャット履歴。

        Returns:
            list[Message]: 初期メッセージのリスト。
        """
        # システムメッセージを初期化
        messages = [Message(role="system", content=SYSTEM_PROMPT)]
        # チャット履歴からメッセージを追加
        for item in history:
            # チャット履歴の各メッセージを追加
            messages.append(Message(role=item.role, content=item.content))
        # 初期メッセージのリストを返す準備が整った
        return messages

    async def prepare(
        self,
        request: ChatCompletionRequest,
    ) -> tuple[list[Message], list[dict[str, object]]]:
        """
        チャット補完の準備を行い、初期メッセージと使用可能なツールのリストを返す。

        Args:
            request (ChatCompletionRequest): チャット補完リクエスト。

        Returns:
            tuple[list[Message], list[dict[str, object]]]: 初期メッセージと使用可能なツールのリスト。
        """
        # リクエストから初期メッセージを生成
        messages = await self._messages(request.messages)
        # 初期メッセージを準備した後に使用可能なツールを取得
        tools = await self.mcp.search_tool(
            settings.allowed_tools,
        )
        logger.warning(
            "AVAILABLE TOOLS=%s",
            [tool["function"]["name"] for tool in tools],
        )
        # ツールのリストを初期化した後に、リクエストで指定されたツールを追加する
        choice = request.tool_choice
        # リクエストで指定されたツールの選択を確認
        for tool in request.tools or []:
            if choice == "none":
                continue
            # リクエストで指定されたツールが "none" の場合はスキップ
            if (
                isinstance(choice, NamedToolChoice)
                and tool.function.name != choice.function.name
            ):
                continue
            # リクエストで指定されたツールが選択されている場合は追加
            tools.append(
                tool.model_dump(exclude_none=True)
            )
        # 最終的に準備されたメッセージとツールのリストを返す
        return messages, tools
    
    async def complete(
        self,
        request: ChatCompletionRequest,
        messages: list[Message],
        tools: list[dict[str, object]],
    ) -> AsyncGenerator[CompletionEvent, None]:
        """
        実行中のチャット補完を生成する非同期ジェネレーター。

        Args:
            request (ChatCompletionRequest): チャット補完リクエスト。
            messages (list[Message]): 初期メッセージのリスト。
            tools (list[dict[str, object]]): 使用可能なツールのリスト。

        Yields:
            CompletionEvent: 補完の進行状況を示すイベント。
        """
        # 補完オプションを初期化
        options: dict[str, object] = {}
        # リクエストから補完オプションを抽出
        for key in ("temperature", "top_p", "seed", "stop"):
            value = getattr(request, key)
            # 補完オプションに値が設定されている場合は追加
            if value is not None:
                options[key] = (
                    [value]
                    if key == "stop" and isinstance(value, str)
                    else value
                )
        # 最大トークン数を補完オプションに設定
        max_tokens = (
            request.max_completion_tokens
            or request.max_tokens
        )
        # 最大トークン数が設定されていない場合は使用不可とする
        if max_tokens is not None:
            options["num_predict"] = max_tokens
        # トークン使用量の初期化
        prompt_tokens = 0
        completion_tokens = 0
        usage_available = True
        # 補完ループを開始
        while True:
            # 各補完の初期化
            content = ""
            calls: list[Message.ToolCall] = []
            # 補完の進行状況を追跡するための変数を初期化
            done_reason: str | None = None
            stream_done = False
            # 補完のトークン使用量を追跡するための変数を初期化  
            prompt_count: int | None = None
            completion_count: int | None = None
            # 補完のレスポンスを取得
            if request.stream:
                responses = self.llm.stream(
                    messages,
                    tools,
                    options,
                )
            else:
                # 非ストリーミングの場合は単一のレスポンスを生成
                async def single() -> AsyncIterator[ChatResponse]:
                    logger.warning(
                        "TOOLS SENT TO LLM=%s",
                        json.dumps(tools, ensure_ascii=False),
                    )
                    yield await self.llm.respond(
                        messages,
                        tools,
                        options,
                    )

                responses = single()
            # レスポンスを逐次処理
            async for response in responses:
                # ストリーミングレスポンスの処理開始
                stream_done = (stream_done or response.done is True)
                # 補完の完了理由を更新
                done_reason = (response.done_reason or done_reason)
                # 補完のトークン使用量を更新
                if response.prompt_eval_count is not None:
                    prompt_count = response.prompt_eval_count
                # 補完のトークン使用量を更新
                if response.eval_count is not None:
                    completion_count = response.eval_count
                # 補完のチャンクを取得
                chunk = response.message
                # ツール呼び出しを収集
                calls.extend(chunk.tool_calls or [])
                #logger.warning(
                #    "LLM TOOL CALLS=%s",
                #    [call.function.name for call in calls],
                #)
                # 補完のコンテンツを取得
                if chunk.content:
                    content += chunk.content
            # 補完が完了していない場合はエラーを発生
            if request.stream and not stream_done:
                raise ChatFailure(
                    "llm_invalid_response",
                    "LLMのストリームが途中で終了しました。",
                    502,
                    True,
                )
            # 補完のトークン使用量を集計
            if prompt_count is None or completion_count is None:
                usage_available = False
            else:
                prompt_tokens += prompt_count
                completion_tokens += completion_count
            # 補完のトークン使用量を設定
            usage = (
                None
                if not usage_available
                else {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": (
                        prompt_tokens
                        + completion_tokens
                    ),
                }
            )
            # 外部ツール呼び出しの処理
            if calls:
                # 外部ツール呼び出しがある場合は、メッセージに追加
                messages.append(
                    Message(role="assistant", tool_calls=calls)
                )
                # 外部ツール呼び出しがある場合は処理を開始
                external_calls: list[ToolCall] = []
                # 外部ツール呼び出しを処理
                for index, call in enumerate(calls):
                    # Backend管理ツール
                    if (call.function.name in settings.allowed_tools):
                        # 許可されたツールの場合はMCPを呼び出す
                        result = await self.mcp.call_tool(
                            call.function.name,
                            call.function.arguments,
                        )
                        logger.warning(
                            "TOOL RESULT=%s",
                            result,
                        )
                        # MCPの呼び出し結果をメッセージに追加
                        messages.append(
                            Message(
                                role="tool",
                                tool_name=call.function.name,
                                content=json.dumps(
                                    result,
                                    ensure_ascii=False,
                                ),
                            )
                        )
                        # 内部ツールの処理が完了したので次の呼び出しに進む
                        continue
                    # クライアント管理ツール
                    external_calls.append(
                        ToolCall(
                            id=f"call_{uuid.uuid4().hex}_{index}",
                            type="function",
                            function=FunctionCall(
                                name=call.function.name,
                                arguments=json.dumps(
                                    call.function.arguments,
                                    ensure_ascii=False,
                                ),
                            ),
                        )
                    )

                if external_calls:
                    yield CompletionEvent(
                        "tools",
                        calls=external_calls,
                    )

                    yield CompletionEvent(
                        "finish",
                        content="tool_calls",
                        usage=usage,
                    )

                    return
                # 内部ツール結果で再推論
                continue
            # tool_choice強制なのにツールが呼ばれなかった
            if (request.tool_choice == "required"
                or isinstance(request.tool_choice, NamedToolChoice)
            ):
                raise ChatFailure(
                    "tool_choice_not_honored",
                    "モデルが指定されたツールを呼び出しませんでした。",
                    502,
                    False,
                )
            # LLMからの応答が空の場合はエラーを投げる
            if not content.strip():
                raise ChatFailure(
                    "llm_invalid_response",
                    "LLMから有効な回答を取得できませんでした。",
                    502,
                    False,
                )
            # LLMからの応答が有効な場合はコンテンツを返す
            yield CompletionEvent(
                "content",
                content=content,
            )
            # LLMからの応答を返した後にfinishイベントを送信
            yield CompletionEvent(
                "finish",
                content=(
                    "length"
                    if done_reason == "length"
                    else "stop"
                ),
                usage=usage,
            )
            # ここで関数を終了して、呼び出し元に制御を戻す
            return