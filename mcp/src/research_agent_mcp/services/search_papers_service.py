import logging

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

logger = logging.getLogger(__name__)


class SearchPapersService:
    def __init__(
        self,
        openalex_service: OpenAlexHybridSearchService | None = None,
        arxiv_service: ArxivSearchService | None = None,
    ) -> None:
        self.openalex_service = (
            openalex_service
            or OpenAlexHybridSearchService(OpenAlexSearchService())
        )
        self.arxiv_service = arxiv_service or ArxivSearchService()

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
            # OpenAlex を優先して検索結果を統合する
            return self.merge_papers(
                openalex_works, 
                arxiv_works,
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

    def merge_papers(
        self,
        openalex: list[OpenAlexWork],
        arxiv: list[OpenAlexWork],
    ) -> list[OpenAlexWork]:
        """
        OpenAlex と arXiv の検索結果を統合する。

        優先順位

        1. DOI
        2. PDF URL
        3. title(lower)

        同一論文が重複した場合は OpenAlex を優先

        Args:
            openalex: OpenAlex の検索結果
            arxiv: arXiv の検索結果

        Returns:
            重複を除外し、関連度スコアと被引用数の降順で並べ替えた論文一覧
        """
        # DOI、PDF URL、タイトルの順に照合して重複を除外する
        merged: dict[str, OpenAlexWork] = {}
        # OpenAlex を先に入れる
        for paper in openalex:
            key = (
                paper.doi
                or paper.pdf_url
                or (paper.title or "").strip().lower()
            )
            # 識別キーがない論文はスキップする
            if not key:
                continue
            # OpenAlex の論文を優先して登録する
            merged[key] = paper
        # arXiv を後から追加
        for paper in arxiv:
            # OpenAlex と同じ優先順位で識別キーを作成する
            key = (
                paper.doi
                or paper.pdf_url
                or (paper.title or "").strip().lower()
            )
            # 識別キーがない論文はスキップする
            if not key:
                continue
            # OpenAlex があれば優先
            if key in merged:
                continue
            # arXiv の論文を追加することをログに記録する
            logger.warning(
                "PAPER MERGED doi=%s title=%s",
                paper.doi,
                paper.title,
            )
            # OpenAlex がない場合のみ arXiv の論文を追加する
            merged[key] = paper
        logger.warning(
            "SEARCH_PAPERS openalex=%s arxiv=%s merged=%s",
            len(openalex),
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