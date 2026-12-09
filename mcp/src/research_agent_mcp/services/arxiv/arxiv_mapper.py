from research_agent_mcp.models.openalex import (
    OpenAlexWork,
)

from research_agent_mcp.models.arxiv import (
    ArxivWork,
)


class ArxivMapper:

    @classmethod
    def to_openalex_work(
        cls,
        paper: ArxivWork,
    ) -> OpenAlexWork:
        """
        Map an arXiv work to an OpenAlexWork model.

        Args:
            paper: The arXiv work to map.

        Returns:
            An OpenAlexWork model populated with the arXiv work's metadata.
        """
        year = None
        # 公開日から発行年を抽出
        if paper.published:
            try:
                year = int(paper.published[:4])
            except Exception:
                pass
        # arXivのメタデータには被引用数が含まれないため、Noneを設定
        return OpenAlexWork(
            openalex_id=f"arxiv:{paper.arxiv_id}",
            title=paper.title,
            year=year,
            cited_by_count=None,
            doi=paper.doi,
            url=paper.abs_url,
            abstract=paper.summary,
            relevance_score=None,
            rerank_score=None,
            pdf_url=paper.pdf_url,
            oa_url=paper.abs_url,
            is_oa=True,
            has_fulltext=paper.pdf_url is not None,
        )