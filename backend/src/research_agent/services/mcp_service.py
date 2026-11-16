import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from datetime import timedelta
from typing import TypeVar

import httpx
from mcp import ClientSession, McpError
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, Tool
from pydantic import ValidationError

from research_agent.config.settings import settings
from research_agent.models.websearch import SearchResponse, WebSearchArguments
from research_agent.services.errors import ChatFailure

logger = logging.getLogger(__name__)
T = TypeVar("T")


def _leaf_errors(error: Exception) -> list[Exception]:
    """AnyIOがセッション終了時にまとめた例外を分類できる形に戻す。"""
    if isinstance(error, ExceptionGroup):
        return [leaf for item in error.exceptions for leaf in _leaf_errors(item)]
    return [error]


class MCPService:
    """許可されたWeb検索だけをStreamable HTTP経由で利用する。"""

    async def _request(self, operation: Callable[[ClientSession], Awaitable[T]]) -> T:
        try:
            # セッションの生成から終了まで同一タスクで行い、接続も確実に解放する。
            async with asyncio.timeout(settings.mcp_timeout_seconds):
                async with httpx.AsyncClient(
                    timeout=settings.mcp_timeout_seconds, follow_redirects=True
                ) as http_client:
                    async with streamable_http_client(
                        settings.mcp_url, http_client=http_client
                    ) as (reader, writer, _):
                        async with ClientSession(
                            reader,
                            writer,
                            read_timeout_seconds=timedelta(seconds=settings.mcp_timeout_seconds),
                        ) as session:
                            await session.initialize()
                            return await operation(session)
        except Exception as error:
            leaves = _leaf_errors(error)
            if len(leaves) == 1 and isinstance(leaves[0], ChatFailure):
                if leaves[0] is error:
                    raise
                raise leaves[0] from error
            if any(
                isinstance(item, (TimeoutError, httpx.TimeoutException))
                or isinstance(item, McpError) and item.error.code == httpx.codes.REQUEST_TIMEOUT
                for item in leaves
            ):
                logger.warning("MCP request timed out")
                raise ChatFailure("mcp_timeout", "検索サーバーがタイムアウトしました。", 504, True) from error
            logger.error("MCP request failed (type=%s)", type(error).__name__)
            raise ChatFailure("mcp_unavailable", "検索サーバーに接続できませんでした。", 503, True) from error

    async def search_tool(self) -> dict[str, object]:
        async def find_tool(session: ClientSession) -> Tool:
            cursor: str | None = None
            seen: set[str] = set()
            while True:
                page = await session.list_tools(cursor=cursor)
                for tool in page.tools:
                    if tool.name == "websearch":
                        return tool
                cursor = page.nextCursor
                if cursor is None:
                    raise ChatFailure("tool_unavailable", "Web検索ツールが利用できません。", 503, True)
                if cursor in seen or len(seen) >= 100:
                    raise ChatFailure("mcp_invalid_response", "検索サーバーの応答が不正です。", 502, False)
                seen.add(cursor)

        tool = await self._request(find_tool)
        # MCPのスキーマをOllamaのfunction形式に変換する。他のMCPツールは公開しない。
        return {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.inputSchema,
            },
        }

    async def search(self, arguments: Mapping[str, object]) -> SearchResponse:
        try:
            validated = WebSearchArguments.model_validate(arguments)
        except ValidationError as error:
            raise ChatFailure("invalid_tool_arguments", "検索条件が不正です。", 502, False) from error

        async def call(session: ClientSession) -> CallToolResult:
            try:
                return await session.call_tool("websearch", validated.model_dump(exclude_unset=True))
            except RuntimeError as error:
                # MCP SDKもサーバーが公開した出力スキーマに対して結果を検証する。
                raise ChatFailure("mcp_invalid_response", "検索サーバーの応答が不正です。", 502, False) from error

        result = await self._request(call)
        # MCP自身の引数検証エラーはisErrorで返り、structuredContentを持たない。
        if result.isError:
            raise ChatFailure("mcp_tool_error", "Web検索ツールの実行に失敗しました。", 502, False)
        try:
            response = SearchResponse.model_validate(result.structuredContent)
        except ValidationError as error:
            raise ChatFailure("mcp_invalid_response", "検索サーバーの応答が不正です。", 502, False) from error

        if response.status == "error":
            assert response.error is not None
            failures = {
                "invalid_request": ("search_invalid_request", "検索条件が不正です。", 502),
                "timeout": ("search_timeout", "Web検索がタイムアウトしました。", 504),
                "rate_limited": ("search_rate_limited", "検索サービスの利用制限に達しました。", 503),
                "provider_error": ("search_provider_error", "検索サービスに接続できませんでした。", 502),
            }
            code, message, status = failures[response.error.code]
            raise ChatFailure(code, message, status, response.error.retryable)
        return response
