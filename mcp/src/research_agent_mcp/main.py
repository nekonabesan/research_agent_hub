from fastmcp import FastMCP
from loguru import logger
import logging

from research_agent_mcp.config.settings import Settings
from research_agent_mcp.services.filesystem_service import FilesystemService
from research_agent_mcp.services.container_filesystem_service import ContainerFilesystemService
from research_agent_mcp.services.search_provider import (
    DuckDuckGoSearchProvider,
    SearchProvider,
    SearXNGSearchProvider,
)
from research_agent_mcp.services.openalex_service import (
    OpenAlexService,
    OpenAlexSearchService,
    OpenAlexHybridSearchService,
)

from research_agent_mcp.services.websearch_service import WebSearchService
from research_agent_mcp.services.download_pdf_service import DownloadPdfService
from research_agent_mcp.services.document_exruct_service import DocumentExructService
from research_agent_mcp.services.document_registry_service import DocumentRegistryService
from research_agent_mcp.services.search_papers_service import SearchPapersService
from research_agent_mcp.tools.filesystem import register_filesystem_tools
from research_agent_mcp.tools.websearch import register_websearch_tools
from research_agent_mcp.tools.search_papers import register_search_papers_tool
from research_agent_mcp.tools.download_pdf import register_download_pdf_tools
from research_agent_mcp.tools.document_exruct import register_document_exruct
from research_agent_mcp.tools.container_filesystem import register_container_filesystem_tools
from research_agent_mcp.tools.get_pdf import register_get_pdf_tool
from research_agent_mcp.tools.openalex import (
    register_openalex_tools, 
    register_openalex_hybrid_search_tool
)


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
            "パスはワークスペースからの相対パスで指定してください。\n"
            "【検索ツールの使い分け】\n"
            "- 学術論文の検索・調査・レビューには必ず `search_papers` を使用してください（`websearch` は使わないこと）。\n"
            "- 一般的なWeb情報やニュースの検索には `websearch` を使用してください。"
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
    websearch_service = WebSearchService(
        provider=search_provider,
        timeout_seconds=settings.websearch_timeout_seconds,
    )
    register_websearch_tools(server, websearch_service)

    # 既存OpenAlex関連ツールの登録※削除予定
    openalex_service = OpenAlexService(
        timeout_seconds=settings.websearch_timeout_seconds,
        api_key=settings.openalex_api_key,
        transport=None,
    )
    #register_openalex_tools(
    #    server, 
    #    openalex_service
    #)

    # Semantic Search含むOpenAlexハイブリッド検索ツールの登録
    #openalex_hybrid_search_service = OpenAlexHybridSearchService(
    #    search_service=OpenAlexSearchService(
    #        timeout_seconds=30,
    #        api_key=settings.openalex_api_key,
    #        transport=None,
    #    )
    #)
    #register_openalex_hybrid_search_tool(
    #    server,
    #    openalex_hybrid_search_service
    #)

    # 論文検索ツールの登録
    register_search_papers_tool(server)

    # PDFダウンロードツールの登録
    download_pdf_service = DownloadPdfService()
    #register_download_pdf_tools(
    #    server, 
    #    download_pdf_service
    #)

    # ドキュメント抽出ツールの登録
    document_exruct_service = DocumentExructService(
        docling_url=settings.docling_url,
    )
    #register_document_exruct(
    #    server,
    #    document_exruct_service,
    #)

    # PDF取得とドキュメント抽出をまとめたツールの登録
    document_registry_service = DocumentRegistryService()
    register_get_pdf_tool(
        server,
        download_pdf_service,
        document_exruct_service,
        document_registry_service,
    )

    # コンテナファイルシステムツールの登録
    container_filesystem_service = ContainerFilesystemService()
    register_container_filesystem_tools(
        mcp=server,
        service=container_filesystem_service
    )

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