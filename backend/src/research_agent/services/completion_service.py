import json
import uuid
import logging

from collections.abc import (
    AsyncGenerator, 
    AsyncIterator,
    Iterator,
)
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from langgraph.config import get_stream_writer
from langgraph.checkpoint.base import BaseCheckpointSaver
from ollama import ChatResponse, Message

from research_agent.services.chat_service import SYSTEM_PROMPT
from research_agent.config.settings import settings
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
from research_agent.agents.graph import ResearchGraph

logger = logging.getLogger(__name__)


class CompiledGraphProtocol(Protocol):
    def astream(
        self,
        input: dict[str, Any],
        config: dict[str, Any] | None = None,
        *,
        stream_mode: str | list[str] = "values",
    ) -> AsyncIterator[Any]:
        ...

@dataclass
class CompletionEvent:
    kind: Literal["content", "tools", "finish"]
    content: str = ""
    calls: list[ToolCall] | None = None
    usage: dict[str, int] | None = None


class CompletionService:
    _LANGGRAPH_CONFIG_KEY = "configurable"
    _LANGGRAPH_THREAD_KEY = "thread_id"

    def __init__(
        self,
        llm: LLMService,
        mcp: MCPService,
        contexts: ToolContextStore,
        graph: CompiledGraphProtocol | None = None,
    ) -> None:
        self.llm = llm
        self.mcp = mcp
        self.contexts = contexts
        self.graph = graph


    async def _graph_runner(
        self,
        request: dict[str, object],
    ) -> dict[str, object]:
        """
        LangGraphから既存の補完処理を呼び出す

        Args:
            request (dict[str, object]): 補完リクエストを含む辞書
        Returns:
            dict[str, object]: 補完イベントとエラー情報を含む辞書
        """
        logger.warning("GRAPH RUNNER START")
        completion_data = request.get("completion")
        message_data = request.get("messages")
        tools_data = request.get("tools")
        # completion、messages、toolsの型を検証する
        if not isinstance(completion_data, dict):
            return {
                "events": [],
                "error": {
                    "code": "invalid_completion",
                    "message": "completion is invalid",
                },
            }
        if not isinstance(message_data, list):
            return {
                "events": [],
                "error": {
                    "code": "invalid_messages",
                    "message": "messages is invalid",
                },
            }
        if not isinstance(tools_data, list):
            return {
                "events": [],
                "error": {
                    "code": "invalid_tools",
                    "message": "tools is invalid",
                },
            }
        # リクエストデータをモデルへ変換する
        completion = ChatCompletionRequest.model_validate(completion_data)
        messages = [
            Message.model_validate(message) if isinstance(message, dict) else message
            for message in message_data
        ]
        # ストリームライターを取得し、イベント収集用のリストを初期化する
        writer = get_stream_writer()
        events: list[dict[str, object]] = []
        # 既存の補完処理を実行し、イベントを収集・即時配信
        async for event in self.complete(
            completion,
            messages,
            tools_data,
        ):
            serialized = self._serialize_event(event)
            events.append(serialized)
            # 1. グラフ完了を待たずにリアルタイムでイベントを送出
            writer(serialized)
        # 2. Checkpointerでの永続化用に全イベント履歴をステートへ返す
        return {
            "events": events,
            "error": None,
        }
    

    def set_checkpointer(
        self, 
        checkpointer: BaseCheckpointSaver[Any] | None,
    ) -> bool:
        """
        FastAPIのlifespanで作成したSaverを補完グラフへ接続する

        Args:
            checkpointer (BaseCheckpointSaver[Any] | None): 補完グラフに接続するSaver
        Returns:
            bool: Checkpointerを接続した場合はTrue、接続しない場合はFalse。
        """
        logger.warning(
            "CHECKPOINTER INITIALIZED=%s",
            checkpointer is not None,
        )
        if checkpointer is None:
            # テストやLANGGRAPH_ENABLED=falseでは既存ループをそのまま使う。
            self.graph = None
            return False
        # 既存の補完処理を実行するランナーをLangGraphに接続する
        self.graph = ResearchGraph(
            self._graph_runner,
            checkpointer,
        ).compile()
        return True

    def _serialize_event(
        self, 
        event: CompletionEvent,
    ) -> dict[str, object]:
        """
        CompletionEventを辞書形式へ変換する。

        Args:
            event (CompletionEvent): チャット補完のイベント。
        Returns:
            dict[str, object]: 補完イベントの辞書データ。
        """
        return {
            "kind": event.kind,
            "content": event.content,
            "calls": [call.model_dump() for call in event.calls or []],
            "usage": event.usage,
        }
    
    def _deserialize_event(
        self, 
        item: dict[str, object]
    ) -> CompletionEvent | None:
        """
        辞書形式のイベントデータをCompletionEventへ変換する。

        Args:
            item (dict[str, object]): 補完イベントの辞書データ。
        Returns:
            CompletionEvent | None: 有効な補完イベント。無効な場合はNone。
        """
        kind = item.get("kind")
        if kind not in {"content", "tools", "finish"}:
            return None
        raw_calls = item.get("calls")
        calls = (
            [ToolCall.model_validate(c) for c in raw_calls if isinstance(c, dict)]
            if isinstance(raw_calls, list)
            else None
        )
        return CompletionEvent(
            kind=kind,
            content=str(item.get("content", "")),
            calls=calls,
            usage=item.get("usage") if isinstance(item.get("usage"), dict) else None,
        )

    async def execute_graph(
        self,
        completion: ChatCompletionRequest,
        messages: list[Message],
        tools: list[dict[str, object]],
        thread_id: str,
    ) -> AsyncGenerator[CompletionEvent, None]:
        """
        LangGraphの永続スレッド上で補完を実行し、既存のCompletionEventへ戻す。

        Args:
            completion (ChatCompletionRequest): チャット補完リクエスト。
            messages (list[Message]): 初期メッセージのリスト。
            tools (list[dict[str, object]]): 使用可能なツールのリスト。
            thread_id (str): LangGraphのスレッドID。

        Yields:
            CompletionEvent: チャット補完のイベント。
        """
        logger.warning(
            "LANGGRAPH ENABLED=%s",
            self.graph is not None,
        )
        logger.warning(
            "LANGGRAPH THREAD=%s",
            thread_id,
        )
        # グラフが未設定の場合は通常の補完処理を実行
        if self.graph is None:
            async for event in self.complete(completion, messages, tools):
                yield event
            return
        # グラフ実行用の初期ステートを構築
        initial_state = {
            "request": {
                "completion": completion.model_dump(exclude_none=True),
                "messages": [m.model_dump(exclude_none=True) for m in messages],
                "tools": tools,
            },
            "events": [],
            "error": None,
        }
        # スレッドIDを指定してLangGraphの実行設定を構築
        config = {
            self._LANGGRAPH_CONFIG_KEY: {
                self._LANGGRAPH_THREAD_KEY: thread_id,
            },
        }
        # 最終ステートを保持する変数を初期化
        final_state: dict[str, Any] | None = None
        # custom(即時イベント) と values(ノード完了後のステート) の両方を受信
        async for mode, chunk in self.graph.astream(
            initial_state,
            config=config,
            stream_mode=["custom", "values"],
        ):
            # 即時イベントは既存のCompletionEventへ変換して返す
            if mode == "custom" and isinstance(chunk, dict):
                event = self._deserialize_event(chunk)
                if event is not None:
                    yield event
            elif mode == "values" and isinstance(chunk, dict):
                final_state = chunk
        logger.warning(
            "LANGGRAPH RESULT KEYS=%s",
            list(final_state.keys()) if final_state is not None else [],
        )
        # 1. 最終ステート自体が受信できなかった場合
        if final_state is None:
            raise ChatFailure(
                "langgraph_missing_state",
                "LangGraphから最終状態を受信できませんでした。",
                500,
                False,
            )
        # 2. 最終ステートにエラーが記録されている場合
        error = final_state.get("error")
        if isinstance(error, dict):
            code = str(error.get("code", "langgraph_execution_failed"))
            message = str(error.get("message", "LangGraphによる処理に失敗しました。"))
            status = int(error.get("status", 500))
            retryable = bool(error.get("retryable", True))
            raise ChatFailure(code, message, status, retryable)
        # 3. 結果のeventsフィールドがリストでない場合（元のainvoke実装と同等の検証）
        if not isinstance(final_state.get("events"), list):
            raise ChatFailure(
                "langgraph_invalid_result",
                "LangGraphから不正な結果が返されました。",
                500,
                False,
            )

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