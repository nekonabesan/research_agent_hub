import logging

from collections.abc import Sequence

from research_agent_mcp.models.openalex import (
    OpenAlexError,
    OpenAlexTimeoutError,
    OpenAlexWork,
)
from research_agent_mcp.models.arxiv import (
    ArxivError,
    ArxivTimeoutError,
)
from research_agent_mcp.services.openalex_service import (
    OpenAlexHybridSearchService,
    OpenAlexSearchService,
)
from research_agent_mcp.services.arxiv_search_service import (
    ArxivSearchService,
)
from research_agent_mcp.services.semantic_scholar_service import (
    SemanticScholarService,
)

logger = logging.getLogger(__name__)


class SearchPapersService:
    def __init__(
        self,
        openalex_service: OpenAlexHybridSearchService | None = None,
        arxiv_service: ArxivSearchService | None = None,
        semantic_scholar_service: SemanticScholarService | None = None,
    ) -> None:
        self.openalex_service = (
            openalex_service
            or OpenAlexHybridSearchService(OpenAlexSearchService())
        )
        self.arxiv_service = arxiv_service or ArxivSearchService()
        self.semantic_scholar_service = (
            semantic_scholar_service or SemanticScholarService()
        )

    async def search(
        self,
        query: str,
        category: str,
        id_list: list[str] | None = None,
        start: int = 0,
        max_results: int = 10,
    ) -> list[OpenAlexWork]:
        try:
            # arXiv で検索する
            arxiv_works = await self.arxiv_service.search(
                query=query,
                category=category,
                id_list=id_list,
                start=start,
                max_results=max_results,
            )
            # OpenAlex で検索する
            openalex_works = await self.openalex_service.search(
                query=query,
                limit=max_results,
            )
            # Semantic Scholar で検索する
            semantic_scholar_works = await self.semantic_scholar_service.search(
                query=query,
                category=category,
                id_list=id_list,
                start=start,
                max_results=max_results,
            )
            # OpenAlex -> Semantic Scholar -> arXiv の優先順位で統合する
            return self.merge_papers(
                openalex=openalex_works,
                arxiv=arxiv_works,
                semantic_scholar=semantic_scholar_works,
            )
        except ArxivError as e:
            logger.exception("Failed to search papers")
            raise
        except ArxivTimeoutError as e:
            logger.exception("Failed to search papers")
            raise
        except OpenAlexError as e:
            logger.exception("Failed to search papers")
            raise
        except OpenAlexTimeoutError as e:
            logger.exception("Failed to search papers")
            raise


    @staticmethod
    def _build_dedup_key(paper: OpenAlexWork) -> str:
        """
        優先順位:
        1. DOI
        2. PDF URL
        3. title(lower)
        """
        return (
            paper.doi
            or paper.pdf_url
            or (paper.title or "").strip().lower()
        )

    @staticmethod
    def _enrich_existing_paper(
        existing: OpenAlexWork,
        incoming: OpenAlexWork,
    ) -> OpenAlexWork:
        """
        優先プロバイダの論文をベースにしつつ、欠損している有用フィールドのみ補完する。
        """
        updates: dict[str, object] = {}
        if not existing.pdf_url and incoming.pdf_url:
            updates["pdf_url"] = incoming.pdf_url
        if not existing.oa_url and incoming.oa_url:
            updates["oa_url"] = incoming.oa_url
        if not existing.abstract and incoming.abstract:
            updates["abstract"] = incoming.abstract
        if not existing.doi and incoming.doi:
            updates["doi"] = incoming.doi
        if not existing.is_oa and incoming.is_oa:
            updates["is_oa"] = True
        if not existing.has_fulltext and incoming.has_fulltext:
            updates["has_fulltext"] = True

        if not updates:
            return existing
        return existing.model_copy(update=updates)


    def merge_papers(
        self,
        openalex: Sequence[OpenAlexWork],
        arxiv: Sequence[OpenAlexWork],
        semantic_scholar: Sequence[OpenAlexWork] = (),
    ) -> list[OpenAlexWork]:
        """
        OpenAlex、Semantic Scholar、arXiv の検索結果を統合する。

        優先順位:
        1. DOI
        2. PDF URL
        3. title(lower)

        同一論文が重複した場合は OpenAlex > Semantic Scholar > arXiv の順で優先し、
        欠損している PDF URL や要旨は後続ソースから補完する。

        Args:
            openalex: OpenAlex の検索結果
            arxiv: arXiv の検索結果
            semantic_scholar: Semantic Scholar の検索結果

        Returns:
            重複を除外し、関連度スコアと被引用数の降順で並べ替えた論文一覧
        """
        merged: dict[str, OpenAlexWork] = {}

        # 優先度順（OpenAlex -> Semantic Scholar -> arXiv）に処理する
        sources: list[tuple[str, Sequence[OpenAlexWork]]] = [
            ("openalex", openalex),
            ("semantic_scholar", semantic_scholar),
            ("arxiv", arxiv),
        ]

        for source_name, papers in sources:
            for paper in papers:
                key = self._build_dedup_key(paper)
                if not key:
                    continue

                if key in merged:
                    merged[key] = self._enrich_existing_paper(merged[key], paper)
                    continue

                if source_name != "openalex":
                    logger.warning(
                        "PAPER MERGED source=%s doi=%s title=%s",
                        source_name,
                        paper.doi,
                        paper.title,
                    )
                merged[key] = paper

        logger.warning(
            "SEARCH_PAPERS openalex=%s semantic_scholar=%s arxiv=%s merged=%s",
            len(openalex),
            len(semantic_scholar),
            len(arxiv),
            len(merged),
        )

        # 関連度スコア、被引用数の順に降順で並べ替える
        return sorted(
            merged.values(),
            key=lambda paper: (
                paper.relevance_score or 0.0,
                paper.cited_by_count or 0,
            ),
            reverse=True,
        )