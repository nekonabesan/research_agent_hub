"""
make test TEST_PATH=tests/unit/service/test_llm_service.py
"""
import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from ollama import Message

from research_agent.services.errors import ChatFailure
from research_agent.services.llm_service import LLMService


def _make_fake_completion(
    content: str = "ok",
    tool_calls: list[dict[str, object]] | None = None,
    finish_reason: str = "stop",
) -> SimpleNamespace:
    """OpenAI ChatCompletion 互換のダミーレスポンスを生成するヘルパー。"""
    formatted_tool_calls = None
    if tool_calls:
        formatted_tool_calls = [
            SimpleNamespace(
                id=f"call_{i}",
                type="function",
                function=SimpleNamespace(
                    name=tc["name"],
                    arguments=json.dumps(tc["arguments"]),
                ),
            )
            for i, tc in enumerate(tool_calls)
        ]

    return SimpleNamespace(
        model="qwen3:latest",
        created=1700000000,
        choices=[
            SimpleNamespace(
                finish_reason=finish_reason,
                message=SimpleNamespace(
                    role="assistant",
                    content=content,
                    tool_calls=formatted_tool_calls,
                ),
            )
        ],
    )


class LLMServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_llm_timeout_and_failure_are_classified(self) -> None:
        service = LLMService()
        failures = (
            (httpx.ReadTimeout("private"), "llm_timeout"),
            (RuntimeError("private"), "llm_unavailable"),
        )
        for error, code in failures:
            with self.subTest(code=code), patch("research_agent.services.llm_service.AsyncOpenAI") as factory:
                mock_create = AsyncMock(side_effect=error)
                factory.return_value.__aenter__.return_value.chat.completions.create = mock_create
                with self.assertRaises(ChatFailure) as caught:
                    await service.chat([Message(role="user", content="hello")], [])
                self.assertEqual(caught.exception.code, code)
                self.assertNotIn("private", caught.exception.message)

    async def test_llm_requests_do_not_block_each_other(self) -> None:
        service = LLMService()
        both_started = asyncio.Event()
        started = 0

        async def fake_create(**kwargs: object) -> object:
            nonlocal started
            started += 1
            if started == 2:
                both_started.set()
            await asyncio.wait_for(both_started.wait(), 1)
            return _make_fake_completion(content="ok")

        with patch("research_agent.services.llm_service.AsyncOpenAI") as factory:
            factory.return_value.__aenter__.return_value.chat.completions.create = fake_create
            replies = await asyncio.gather(
                *(service.chat([Message(role="user", content="hi")], []) for _ in range(2))
            )
        self.assertEqual([reply.content for reply in replies], ["ok", "ok"])

    async def test_tool_calls_and_no_think_normalization(self) -> None:
        service = LLMService()
        captured_kwargs: dict[str, object] = {}

        async def fake_create(**kwargs: object) -> object:
            captured_kwargs.update(kwargs)
            return _make_fake_completion(
                content="",
                tool_calls=[{"name": "get_pdf", "arguments": {"url": "https://example.com"}}],
                finish_reason="tool_calls",
            )

        with patch("research_agent.services.llm_service.AsyncOpenAI") as factory:
            factory.return_value.__aenter__.return_value.chat.completions.create = fake_create
            reply = await service.chat(
                [
                    Message(role="system", content="You are a researcher."),
                    Message(role="user", content="Read this paper"),
                ],
                [{"type": "function", "function": {"name": "get_pdf"}}],
            )

        # システムプロンプトに /no_think が自動付与されていること
        sent_messages = captured_kwargs["messages"]
        assert isinstance(sent_messages, list)
        self.assertIn("/no_think", sent_messages[0]["content"])

        # Tool Calling の結果が ollama.Message 互換で復元されていること
        self.assertIsNotNone(reply.tool_calls)
        assert reply.tool_calls is not None
        self.assertEqual(reply.tool_calls[0].function.name, "get_pdf")
        self.assertEqual(reply.tool_calls[0].function.arguments, {"url": "https://example.com"})
