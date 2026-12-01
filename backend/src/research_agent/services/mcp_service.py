import asyncio
import httpx
import logging

from collections.abc import Awaitable, Callable, Mapping
from datetime import timedelta
from typing import TypeVar

from mcp import ClientSession, McpError
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, Tool
from pydantic import ValidationError

from research_agent.config.settings import settings
from research_agent.models.search import SearchResult, SearchResponse
from research_agent.models.websearch import WebSearchArguments
from research_agent.services.errors import ChatFailure

logger = logging.getLogger(__name__)
T = TypeVar("T")


def _leaf_errors(error: Exception) -> list[Exception]:
    """AnyIOがセッション終了時にまとめた例外を分類できる形に戻す。"""
    if isinstance(error, ExceptionGroup):
        return [leaf for item in error.exceptions for leaf in _leaf_errors(item)]
    return [error]


class MCPService:
    """
    許可されたWeb検索だけをStreamable HTTP経由で利用する。
    """

    async def _request(
        self, 
        operation: Callable[[ClientSession], 
        Awaitable[T]]
    ) -> T:
        """
        MCPセッションを用いて指定された操作を実行する。

        Args:
            operation: ClientSession を引数に取り、非同期で結果を返すコール可能オブジェクト。

        Returns:
            操作の結果。

        Raises:
            ChatFailure: 操作中に発生した各種エラー。
        """
        try:
            # セッションの生成から終了まで同一タスクで行い、接続も確実に解放する。
            async with asyncio.timeout(settings.mcp_timeout_seconds):
                async with httpx.AsyncClient(
                    timeout=settings.mcp_timeout_seconds, follow_redirects=True
                ) as http_client:
                    # Streamable HTTPクライアントを用いてMCPセッションを確立する。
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
        except ChatFailure as error:
            logger.exception(f"CHAT FAILURE OCCURRED: {error}")
            raise ChatFailure("chat_failure", f"チャットで障害が発生しました: {error}", 500, True) from error
        except asyncio.TimeoutError as error:
            logger.exception(f"ASYNCIO TIMEOUT: {error}")
            raise ChatFailure("asyncio_timeout", f"非同期処理がタイムアウトしました: {error}", 504, True) from error
        except httpx.TimeoutException as error:
            logger.exception(f"HTTPX TIMEOUT: {error}")
            raise ChatFailure("httpx_timeout", f"HTTPXでタイムアウトしました: {error}", 504, True) from error
        except McpError as error:
            logger.exception(f"MCP ERROR: {error}")
            raise ChatFailure("mcp_error", f"MCPでエラーが発生しました: {error}", 500, True) from error
        except ExceptionGroup as error:
            logger.exception(f"EXCEPTION GROUP: {error}")
            raise ChatFailure("exception_group", f"例外グループが発生しました: {error}", 500, True) from error
        except Exception as error:
            logger.exception(f"UNEXPECTED ERROR: {error}")
            raise ChatFailure("unexpected_error", f"予期しないエラーが発生しました: {error}", 500, True) from error

            
    async def search_tool(
        self,
        list_tools: list[str] | None = None,
    ) -> list[dict[str, object]]:
        """
        指定されたツールのリストに基づいて、利用可能なツールを検索する。

        Args:
            list_tools: 許可されたツールの名前のリスト。Noneの場合は全てのツールを許可する。

        Returns:
            利用可能なツールの情報を含む辞書のリスト。

        Raises:
            ChatFailure: ツールの検索中に発生した各種エラー。
        """
        # 指定されたツールのリストをセットに変換する。
        allowed = set(list_tools or [])
        logger.warning("ALLOWED TOOLS=%s", allowed)
        # MCPに対してツール検索を行う内部関数を定義する。
        async def find_tools(
            session: ClientSession,
        ) -> list[Tool]:
            cursor: str | None = None
            seen: set[str] = set()
            found: list[Tool] = []
            # ページネーションをたどり、利用可能なツールを収集する。
            while True:
                page = await session.list_tools(cursor=cursor)
                logger.warning(
                    "MCP TOOLS=%s",
                    [tool.name for tool in page.tools],
                )
                # 各ページのツールを確認し、許可されたツールのみを収集する。
                for tool in page.tools:
                    logger.warning("MCP FOUND TOOL=%s", tool.name)
                    if not allowed or tool.name in allowed:
                        logger.warning("MCP ALLOWED TOOL=%s", tool.name)
                        found.append(tool)
                # ツールが許可されていない場合は無視する。
                cursor = page.nextCursor
                # 次のページのカーソルを更新する。
                if cursor is None:
                    break
                # 同じカーソルが再度出現した場合や、ページ数が多すぎる場合は不正な応答とみなす。
                if cursor in seen or len(seen) >= 100:
                    raise ChatFailure(
                        "mcp_invalid_response",
                        "検索サーバーの応答が不正です。",
                        502,
                        False,
                    )
                # ページネーションのカーソルを記録する。
                seen.add(cursor)
            # 許可されたツールが存在しない場合はエラーとする。
            if allowed and not found:
                raise ChatFailure(
                    "tool_unavailable",
                    "利用可能なツールがありません。",
                    503,
                    True,
                )
            # 見つかったツールを返す。
            return found
        # MCPに対してツール検索を実行する。
        tools = await self._request(find_tools)
        for tool in tools:
            logger.warning("MCP REGISTERED TOOL=%s", tool.name)
        # ツール情報を辞書形式に変換して返す。
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description or "",
                    "parameters": tool.inputSchema,
                },
            }
            for tool in tools
        ]

    async def call_tool(
        self,
        tool_name: str,
        arguments: Mapping[str, object],
    ) -> dict[str, object]:
        """
        指定されたツールを呼び出す。

        Args:
            tool_name: 呼び出すツールの名前。
            arguments: ツールに渡す引数のマッピング。

        Returns:
            ツールの実行結果を含む辞書。

        Raises:
            ChatFailure: ツールの呼び出し中に発生した各種エラー。
        """
        async def call(
            session: ClientSession,
        ) -> CallToolResult:
            try:
                return await session.call_tool(
                    tool_name,
                    dict(arguments),
                )
            except RuntimeError as error:
                raise ChatFailure(
                    "mcp_invalid_response",
                    "検索サーバーの応答が不正です。",
                    502,
                    False,
                ) from error

        result = await self._request(call)

        if result.isError:
            raise ChatFailure(
                "mcp_tool_error",
                f"{tool_name} の実行に失敗しました。",
                502,
                False,
            )

        return (
            result.structuredContent
            if result.structuredContent is not None
            else {}
        )

    async def search(
        self,
        arguments: Mapping[str, object],
    ) -> SearchResponse:
        """
        Web検索を実行する。

        Args:
            arguments: Web検索ツールに渡す引数のマッピング。

        Returns:
            Web検索の結果を含む SearchResponse オブジェクト。

        Raises:
            ChatFailure: Web検索中に発生した各種エラー。
        """
        # Web検索ツールの引数を検証する
        try:
            validated = WebSearchArguments.model_validate(
                arguments,
            )
        except ValidationError as error:
            raise ChatFailure(
                "invalid_tool_arguments",
                "検索条件が不正です。",
                502,
                False,
            ) from error
        # Web検索ツールを呼び出す
        response = await self.call_tool(
            "websearch",
            validated.model_dump(exclude_unset=True),
        )
        # Web検索ツールの呼び出し結果を検証する
        try:
            result = SearchResponse.model_validate(
                response,
            )
        except ValidationError as error:
            raise ChatFailure(
                "mcp_invalid_response",
                "検索サーバーの応答が不正です。",
                502,
                False,
            ) from error
        # エラー時は、MCPのエラーコードに基づき適切なユーザー向けエラーに変換する
        if result.status == "error":
            # MCPエラーコードを、ユーザーにとって分かりやすい検索エラーコードおよびメッセージに対応付ける
            failures = {
                "invalid_request": (
                    "search_invalid_request",
                    "検索条件が不正です。",
                    502,
                ),
                "timeout": (
                    "search_timeout",
                    "Web検索がタイムアウトしました。",
                    504,
                ),
                "rate_limited": (
                    "search_rate_limited",
                    "検索サービスの利用制限に達しました。",
                    503,
                ),
                "provider_error": (
                    "search_provider_error",
                    "検索サービスに接続できませんでした。",
                    502,
                ),
            }
            # MCPエラーコードに対応するユーザー向けエラー情報を取得する
            code, message, status = failures[
                result.error.code
            ]
            # MCPエラーコードに対応するユーザー向けエラー情報が存在しない場合は、汎用エラーとする
            raise ChatFailure(
                code,
                message,
                status,
                result.error.retryable,
            )
        # 成功時はそのまま結果を返す
        return result
