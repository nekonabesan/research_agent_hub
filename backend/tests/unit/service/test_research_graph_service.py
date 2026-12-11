"""
make test TEST_PATH=tests/unit/service/test_research_graph_service.py
"""
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from ollama import Message

from research_agent.models.openai_chat import ChatCompletionRequest, ChatMessage
from research_agent.services.completion_service import CompletionEvent
from research_agent.services.errors import ChatFailure
from research_agent.services.research_graph_service import ResearchGraphService


async def _mock_astream_generator(
    chunks: list[tuple[str, dict[str, Any]]],
) -> AsyncIterator[tuple[str, dict[str, Any]]]:
    """graph.astream の戻り値をシミュレートする非同期ジェネレーター。"""
    for item in chunks:
        yield item


@pytest.fixture
def sample_request() -> tuple[ChatCompletionRequest, list[Message], list[dict[str, object]]]:
    """execute メソッドに渡すテスト用リクエストデータ一式。"""
    completion = ChatCompletionRequest(
        model="qwen2.5:14b",
        messages=[ChatMessage(role="user", content="マルチエージェントの最新動向を調査して")],
    )
    messages = [Message(role="user", content="マルチエージェントの最新動向を調査して")]
    tools: list[dict[str, object]] = []
    return completion, messages, tools


class TestResearchGraphService:
    """ResearchGraphService のユニットテスト。"""

    @pytest.mark.asyncio
    @patch("research_agent.services.research_graph_service.ResearchGraphRunner")
    async def test_execute_yields_completion_events_from_custom_stream(
        self,
        mock_runner_cls: MagicMock,
        sample_request: tuple[ChatCompletionRequest, list[Message], list[dict[str, object]]],
    ) -> None:
        """正常系: custom ストリームのチャンクが CompletionEvent に変換されて順次 yield されること。"""
        completion, messages, tools = sample_request

        stream_chunks: list[tuple[str, dict[str, Any]]] = [
            ("custom", {"kind": "content", "content": "論文を検索中...\n"}),
            (
                "custom",
                {
                    "kind": "tools",
                    "calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {
                                "name": "openalex_hybrid_search",
                                "arguments": '{"query": "multi-agent"}',
                            },
                        }
                    ],
                },
            ),
            ("custom", {"kind": "content", "content": "調査結果をまとめました。"}),
            (
                "custom",
                {
                    "kind": "finish",
                    "content": "stop",
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
                },
            ),
            ("values", {"events": [{"agent": "research"}], "error": None}),
        ]

        mock_compiled_graph = MagicMock()
        mock_compiled_graph.astream.return_value = _mock_astream_generator(stream_chunks)
        mock_runner_cls.return_value.graph = mock_compiled_graph

        service = ResearchGraphService(
            llm=MagicMock(),
            checkpointer=None,
        )
        collected_events: list[CompletionEvent] = [
            event
            async for event in service.execute(
                completion=completion,
                messages=messages,
                tools=tools,
                thread_id="thread-123",
            )
        ]

        # 検証: 4つの CompletionEvent が順序通りに変換されていること
        assert len(collected_events) == 4

        assert collected_events[0].kind == "content"
        assert collected_events[0].content == "論文を検索中...\n"

        assert collected_events[1].kind == "tools"
        assert collected_events[1].calls is not None
        assert len(collected_events[1].calls) == 1
        assert collected_events[1].calls[0].function.name == "openalex_hybrid_search"

        assert collected_events[2].kind == "content"
        assert collected_events[2].content == "調査結果をまとめました。"

        assert collected_events[3].kind == "finish"
        assert collected_events[3].content == "stop"
        assert collected_events[3].usage == {
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "total_tokens": 150,
        }

        # 検証: astream に thread_id と stream_mode が正しく渡されていること
        call_args, call_kwargs = mock_compiled_graph.astream.call_args
        assert call_kwargs["config"] == {"configurable": {"thread_id": "thread-123"}}
        assert call_kwargs["stream_mode"] == ["custom", "values"]
        assert "completion" in call_args[0]["request"]

    @pytest.mark.asyncio
    @patch("research_agent.services.research_graph_service.ResearchGraphRunner")
    async def test_execute_ignores_unknown_custom_events(
        self,
        mock_runner_cls: MagicMock,
        sample_request: tuple[ChatCompletionRequest, list[Message], list[dict[str, object]]],
    ) -> None:
        """未知の kind を持つ custom チャンクは無視され、有効なイベントのみ返ること。"""
        completion, messages, tools = sample_request

        stream_chunks: list[tuple[str, dict[str, Any]]] = [
            ("custom", {"kind": "debug_log", "content": "internal state"}),
            ("custom", {"kind": "content", "content": "有効な応答"}),
            ("values", {"events": [], "error": None}),
        ]

        mock_compiled_graph = MagicMock()
        mock_compiled_graph.astream.return_value = _mock_astream_generator(stream_chunks)
        mock_runner_cls.return_value.graph = mock_compiled_graph

        service = ResearchGraphService(llm=MagicMock())
        events = [
            event
            async for event in service.execute(completion, messages, tools, "thread-456")
        ]

        assert len(events) == 1
        assert events[0].kind == "content"
        assert events[0].content == "有効な応答"

    @pytest.mark.asyncio
    @patch("research_agent.services.research_graph_service.ResearchGraphRunner")
    async def test_execute_raises_chat_failure_when_final_state_has_error(
        self,
        mock_runner_cls: MagicMock,
        sample_request: tuple[ChatCompletionRequest, list[Message], list[dict[str, object]]],
    ) -> None:
        """異常系: 最終Stateに error が格納されている場合、ChatFailure が送出されること。"""
        completion, messages, tools = sample_request

        stream_chunks: list[tuple[str, dict[str, Any]]] = [
            ("custom", {"kind": "content", "content": "調査開始..."}),
            (
                "values",
                {
                    "events": [],
                    "error": {
                        "code": "research_agent_failed",
                        "message": "MCPサーバーへの接続に失敗しました",
                        "status": 502,
                        "retryable": True,
                    },
                },
            ),
        ]

        mock_compiled_graph = MagicMock()
        mock_compiled_graph.astream.return_value = _mock_astream_generator(stream_chunks)
        mock_runner_cls.return_value.graph = mock_compiled_graph

        service = ResearchGraphService(llm=MagicMock())

        with pytest.raises(ChatFailure) as exc_info:
            async for _ in service.execute(completion, messages, tools, "thread-err"):
                pass

        assert exc_info.value.code == "research_agent_failed"
        assert exc_info.value.message == "MCPサーバーへの接続に失敗しました"
        assert exc_info.value.http_status == 502

    @patch("research_agent.services.research_graph_service.ResearchGraphRunner")
    def test_set_checkpointer_recompiles_graph(
        self,
        mock_runner_cls: MagicMock,
    ) -> None:
        """set_checkpointer 呼び出し時に runner 経由でグラフが再コンパイルされること。"""
        mock_runner = MagicMock()
        mock_runner_cls.return_value = mock_runner

        service = ResearchGraphService(
            llm=MagicMock(),
            checkpointer=None,
        )
        mock_saver = MagicMock()
        updated_graph = MagicMock()
        mock_runner.set_checkpointer.return_value = True
        mock_runner.graph = updated_graph

        result = service.set_checkpointer(mock_saver)

        assert result is True
        assert service.checkpointer is mock_saver
        mock_runner.set_checkpointer.assert_called_once_with(mock_saver)
        assert service.graph is updated_graph

    @patch("research_agent.services.research_graph_service.ResearchGraphRunner")
    def test_set_execution_mode_switches_graph(
        self,
        mock_runner_cls: MagicMock,
    ) -> None:
        """set_execution_mode 呼び出し時に runner.set_mode でグラフが切り替わること。"""
        mock_runner = MagicMock()
        mock_runner_cls.return_value = mock_runner
        switched_graph = MagicMock()
        mock_runner.set_mode.return_value = switched_graph

        service = ResearchGraphService(llm=MagicMock(), execution_mode="series")
        service.set_execution_mode("parallel")

        mock_runner.set_mode.assert_called_once_with("parallel")
        assert service.graph is switched_graph
