"""
make mcp-test-file tests/unit/service/test_search_papers_service.py
"""
import pytest

from research_agent_mcp.models.openalex import (
    OpenAlexWork,
)
from research_agent_mcp.services.search_papers_service import (
    SearchPapersService,
)


class TestMergePapers:

    def test_merge_papers_keeps_distinct_records(
        self,
    ) -> None:

        service = SearchPapersService()

        openalex = [
            OpenAlexWork(
                openalex_id="oa1",
                title="Paper A",
                doi="10.1000/a",
                relevance_score=10.0,
            )
        ]

        arxiv = [
            OpenAlexWork(
                openalex_id="arxiv1",
                title="Paper B",
                doi="10.1000/b",
                relevance_score=5.0,
            )
        ]

        result = service.merge_papers(
            openalex=openalex,
            arxiv=arxiv,
        )

        assert len(result) == 2

    def test_merge_papers_prefers_openalex_by_doi(
        self,
    ) -> None:

        service = SearchPapersService()

        openalex = [
            OpenAlexWork(
                openalex_id="oa1",
                title="OpenAlex Paper",
                doi="10.1000/shared",
                relevance_score=50.0,
            )
        ]

        arxiv = [
            OpenAlexWork(
                openalex_id="arxiv1",
                title="Arxiv Paper",
                doi="10.1000/shared",
                relevance_score=1.0,
            )
        ]

        result = service.merge_papers(
            openalex=openalex,
            arxiv=arxiv,
        )

        assert len(result) == 1

        assert (
            result[0].title
            == "OpenAlex Paper"
        )

    def test_merge_papers_prefers_openalex_by_pdf_url(
        self,
    ) -> None:

        service = SearchPapersService()

        openalex = [
            OpenAlexWork(
                openalex_id="oa1",
                title="A",
                pdf_url="https://example.com/paper.pdf",
            )
        ]

        arxiv = [
            OpenAlexWork(
                openalex_id="arxiv1",
                title="B",
                pdf_url="https://example.com/paper.pdf",
            )
        ]

        result = service.merge_papers(
            openalex=openalex,
            arxiv=arxiv,
        )

        assert len(result) == 1

        assert (
            result[0].openalex_id
            == "oa1"
        )

    def test_merge_papers_prefers_openalex_by_title(
        self,
    ) -> None:

        service = SearchPapersService()

        openalex = [
            OpenAlexWork(
                openalex_id="oa1",
                title="Same Paper",
            )
        ]

        arxiv = [
            OpenAlexWork(
                openalex_id="arxiv1",
                title="same paper",
            )
        ]

        result = service.merge_papers(
            openalex=openalex,
            arxiv=arxiv,
        )

        assert len(result) == 1

        assert (
            result[0].openalex_id
            == "oa1"
        )

    def test_merge_papers_sorts_by_relevance(
        self,
    ) -> None:

        service = SearchPapersService()

        openalex = [
            OpenAlexWork(
                openalex_id="oa1",
                title="High",
                relevance_score=100.0,
            ),
            OpenAlexWork(
                openalex_id="oa2",
                title="Low",
                relevance_score=1.0,
            ),
        ]

        result = service.merge_papers(
            openalex=openalex,
            arxiv=[],
        )

        assert result[0].title == "High"

        assert result[1].title == "Low"

    def test_merge_papers_sorts_by_citation_when_relevance_equal(
        self,
    ) -> None:

        service = SearchPapersService()

        openalex = [
            OpenAlexWork(
                openalex_id="oa1",
                title="Paper A",
                relevance_score=10.0,
                cited_by_count=50,
            ),
            OpenAlexWork(
                openalex_id="oa2",
                title="Paper B",
                relevance_score=10.0,
                cited_by_count=10,
            ),
        ]

        result = service.merge_papers(
            openalex=openalex,
            arxiv=[],
        )

        assert (
            result[0].cited_by_count
            == 50
        )