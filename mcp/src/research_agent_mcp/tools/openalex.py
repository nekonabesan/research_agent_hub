from fastmcp import FastMCP

from research_agent_mcp.services.openalex_service import (
    OpenAlexService,
)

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
        # OpenAlexサービスを使用して論文情報を検索する。
        works = await service.search(
            query=query,
            limit=limit,
        )
        # 検索結果を整形して返す。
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