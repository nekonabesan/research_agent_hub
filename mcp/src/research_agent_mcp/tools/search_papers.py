import logging

from fastmcp import FastMCP
from typing import Annotated
from pydantic import Field


from research_agent_mcp.models.arxiv import SearchCategory
from research_agent_mcp.models.openalex import OpenAlexWork

from research_agent_mcp.services.search_papers_service import (
    SearchPapersService,
)

logger = logging.getLogger(__name__)

def register_search_papers_tool(
    server: FastMCP,
    service: SearchPapersService | None = None,
) -> None:
    search_service = service or SearchPapersService()

    @server.tool(
        name="search_papers",
        description=(
            "Search academic papers across OpenAlex and arXiv. "
            "ALWAYS prefer this tool over general web search when the user asks to "
            "find papers, do literature reviews, check arXiv/OpenAlex, or research academic topics. "
            "Returns structured metadata including title, abstract, DOI, and PDF URL."
        ),
        tags={"research", "paper", "academic", "literature"},
    )
    async def search_papers(
        query: Annotated[
            str,
            Field(
                description="Academic search query (e.g., 'Vision Language Action Models', 'OpenVLA')."
            ),
        ],
        category: Annotated[
            SearchCategory,
            Field(
                description=(
                    "Target search field for arXiv: 'ti' (title, default), "
                    "'au' (author), 'abs' (abstract), 'co' (comment), "
                    "'jr' (journal reference), 'cat' (category), "
                    "'rn' (report number), 'all' (all fields)."
                )
            ),
        ] = "ti",
        id_list: Annotated[
            list[str] | None,
            Field(
                description="Optional list of specific arXiv paper IDs to fetch directly (e.g., ['2406.09246'])."
            ),
        ] = None,
        start: Annotated[
            int,
            Field(description="Zero-based offset into the result set. Defaults to 0."),
        ] = 0,
        max_results: Annotated[
            int,
            Field(description="Maximum number of papers to return (recommended: 5-20)."),
        ] = 10,
    ) -> list[OpenAlexWork]:
        """
        Args:

            query:
                Academic search query.
                Examples:
                - "Vision Language Action Models"
                - "OpenVLA"
                - "Model Predictive Control humanoid robots"
            category:
                arXiv search category.
                Examples: 
                "ti" (title), "au" (author), "abs" (abstract),
                "co" (comment), "jr" (journal reference), "cat" (category),
                "rn" (report number), "all" (all fields).
            id_list:
                Optional list of arXiv paper IDs to retrieve directly.
                Examples:
                - ["2406.09246"]
                - ["2410.24164"]
            start:
                Zero-based offset into the result set.
                Typically 0.

            max_results:
                Maximum number of papers to return.
                Recommended range: 5-20.
        
        Returns:
            A list of normalized OpenAlexWork results.
        """
        return await search_service.search(
            query=query,
            category=category,
            id_list=id_list,
            start=start,
            max_results=max_results,
        )