"""
make test TEST_PATH=tests/unit/api/test_chat.py
"""
import asyncio
import json
import unittest
from collections.abc import Awaitable, Callable
from unittest.mock import AsyncMock, patch

import httpx
from mcp import ClientSession
from mcp.types import CallToolResult, ListToolsResult
from ollama import ChatResponse, Message

from research_agent.models.websearch import SearchResponse
from research_agent.services.chat_service import ChatService
from research_agent.services.errors import ChatFailure
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService


def tool_call(name: str = "websearch", arguments: dict | None = None) -> Message:
    return Message.model_validate({
        "role": "assistant",
        "tool_calls": [{"function": {"name": name, "arguments": arguments or {"query": "topic"}}}],
    })


def search_result(results: list | None = None) -> SearchResponse:
    return SearchResponse.model_validate({
        "status": "success",
        "query": "topic",
        "results": results or [],
        "error": None,
    })


