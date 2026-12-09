import logging

from fastmcp import FastMCP

from research_agent_mcp.models.openalex import (
    OpenAlexSearchResult,
    OpenAlexHybridSearchResult,
)
from research_agent_mcp.services.openalex_service import (
    OpenAlexService,
    OpenAlexHybridSearchService,
)

logger = logging.getLogger(__name__)

def register_openalex_tools(
    server: FastMCP,
    service: OpenAlexService,
) -> None:
    @server.tool(
        name="openalex_search",
        description="Search academic papers using OpenAlex.",
        tags={"research", "paper"},
    )
    async def openalex_search(
        query: str,
        limit: int = 10,
    ) -> OpenAlexSearchResult:
        works = await service.search(
            query=query,
            limit=limit,
        )

        return OpenAlexSearchResult(
            query=query,
            count=len(works),
            papers=list(works),
        )


def register_openalex_hybrid_search_tool(
    server: FastMCP,
    service: OpenAlexHybridSearchService,
) -> None:
    @server.tool(
        name="openalex_hybrid_search",
        description=(
            "Hybrid search using OpenAlex keyword and semantic search. "
            "When investigating academic papers, use limit>=5."
        ),
        tags={"research", "paper", "semantic"},
    )
    async def openalex_hybrid_search(
        query: str,
        limit: int = 20,
    ) -> OpenAlexHybridSearchResult:
        # Perform the hybrid search using the service
        works = await service.search(
            query=query,
            limit=limit,
        )
        # Construct the result object from the search results
        result = OpenAlexHybridSearchResult(
            query=query,
            search_type="hybrid",
            count=len(works),
            papers=list(works),
        )
        logger.warning(
            "papers_type=%s",
            type(result.papers),
        )

        logger.warning(
            "papers_len=%s",
            len(result.papers),
        )

        #logger.warning(
        #    "papers_repr=%r",
        #    result.papers,
        #)
        return result