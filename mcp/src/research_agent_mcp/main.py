from fastmcp import FastMCP
from loguru import logger
import logging

from research_agent_mcp.config.settings import Settings
from research_agent_mcp.services.filesystem_service import FilesystemService
from research_agent_mcp.services.search_provider import (
    DuckDuckGoSearchProvider,
    SearchProvider,
    SearXNGSearchProvider,
)
from research_agent_mcp.services.openalex_service import (
    OpenAlexService,
)
from research_agent_mcp.services.websearch_service import WebSearchService
from research_agent_mcp.tools.filesystem import register_filesystem_tools
from research_agent_mcp.tools.websearch import register_websearch_tools
from research_agent_mcp.tools.openalex import register_openalex_tools

logger = logging.getLogger(__name__)


def create_search_provider(settings: Settings) -> SearchProvider:
    """設定に応じて外部検索または自己ホスト型検索プロバイダを生成する。"""
    if settings.websearch_provider == "ddgs":
        return DuckDuckGoSearchProvider(
            timeout_seconds=settings.websearch_timeout_seconds,
        )

    if settings.searxng_base_url is None:
        raise ValueError(
            "MCP_SEARXNG_BASE_URL is required when MCP_WEBSEARCH_PROVIDER=searxng"
        )

    return SearXNGSearchProvider(
        base_url=str(settings.searxng_base_url),
        timeout_seconds=settings.websearch_timeout_seconds,
    )


def create_server(settings: Settings | None = None) -> FastMCP:
    """
    公開するFastMCPサーバーを一つ生成し、すべてのツールを登録する
    Args:
        settings: サーバー設定。指定しない場合はデフォルト設定を使用する。
    Returns:
        FastMCP: 設定に従い構成されたFastMCPサーバーインスタンス。
    """
    settings = settings or Settings()
    server = FastMCP(
        "research-agent-mcp",
        instructions=(
            "ファイル操作は設定済みワークスペース内に限定されます。"
            "パスはワークスペースからの相対パスで指定してください。"
        ),
    )

    # 1. ファイルシステム関連ツールの登録
    filesystem = FilesystemService(settings.filesystem_root)
    register_filesystem_tools(
        server,
        filesystem,
        write_enabled=settings.filesystem_write_enabled,
    )

    # 検索先は設定から注入し、自己ホスト型SearXNGへ切り替えられるようにする。
    search_provider = create_search_provider(settings)
    logger.info(
        "Using search provider={}",
        type(search_provider).__name__,
    )
    websearch_service = WebSearchService(
        provider=search_provider,
        timeout_seconds=settings.websearch_timeout_seconds,
    )
    register_websearch_tools(server, websearch_service)

    # OpenAlex関連ツールの登録
    openalex_service = OpenAlexService(
        timeout_seconds=settings.websearch_timeout_seconds,
        api_key=settings.openalex_api_key,
        transport=None,
    )
    logger.warning("REGISTERING OPENALEX TOOLS")
    register_openalex_tools(
        server, 
        openalex_service
    )
    logger.warning("REGISTERED OPENALEX TOOLS")
    # health check tool registration
    @server.tool(
        name="health",
        description="MCPサーバーが応答可能か確認します。",
        tags={"health"},
    )
    def health() -> str:
        """簡易的な稼働応答を返す。"""
        return "ok"

    return server


settings = Settings()
mcp = create_server(settings)


def main() -> None:
    """設定に従いStreamable HTTPでサーバーを起動する。"""
    mcp.run(
        transport="http",
        host=settings.host,
        port=settings.port,
    )