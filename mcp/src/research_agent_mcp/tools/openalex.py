from fastmcp import FastMCP

from research_agent_mcp.services.openalex_service import (
    OpenAlexService,
    OpenAlexHybridSearchService,
)

# 論文情報を辞書形式に変換するユーティリティ関数
def serialize_work(work) -> dict[str, object]:
    return {
        "title": work.title,
        "year": work.year,
        "cited_by_count": work.cited_by_count,
        "doi": work.doi,
        "url": work.url,
        "abstract": work.abstract,
        "relevance_score": work.relevance_score,
        "rerank_score": work.rerank_score,
        "pdf_url": work.pdf_url,
        "oa_url": work.oa_url,
        "is_oa": work.is_oa,
        "has_fulltext": work.has_fulltext,
    }

# 既存OpenAlex検索ツールの登録関数
def register_openalex_tools(
    server: FastMCP,
    service: OpenAlexService,
) -> None:
    # OpenAlex関連ツールの登録
    @server.tool(
        name="openalex_search",
        description="Search academic papers using OpenAlex.",
        tags={"research", "paper"},
    )
    async def openalex_search(
        query: str,
        limit: int = 10,
    ) -> dict[str, object]:
        # OpenAlexサービスを使用して論文情報を検索
        works = await service.search(
            query=query,
            limit=limit,
        )
        # 検索結果を整形して返す
        return {
            "query": query,
            "count": len(works),
            "papers": [
                {
                    "title": work.title,
                    "year": work.year,
                    "cited_by_count": work.cited_by_count,
                    "doi": work.doi,
                    "url": work.url,
                    "abstract": work.abstract,
                }
                for work in works
            ],
        }

# Semantic Search含むOpenAlexハイブリッド検索ツールの登録関数
def register_openalex_hybrid_search_tool(
    server: FastMCP,
    service: OpenAlexHybridSearchService,
) -> None:
    # OpenAlexハイブリッド検索ツールの登録
    @server.tool(
        name="openalex_hybrid_search",
        description=(
            "Hybrid search using "
            "OpenAlex keyword and semantic search."
        ),
        tags={"research", "paper", "semantic"},
    )
    async def openalex_hybrid_search(
        query: str,
        limit: int = 10,
    ) -> dict[str, object]:
        # OpenAlexハイブリッド検索を実行
        works = await service.search(
            query=query,
            limit=limit,
        )
        # 検索結果を整形して返す
        return {
            "query": query,
            "search_type": "hybrid",
            "count": len(works),
            "papers": [
                serialize_work(work)
                for work in works
            ],
        }



    