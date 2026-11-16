from enum import Enum


class QueryCategory(str, Enum):
    GENERAL = "general"
    CODE = "code"
    RESEARCH = "research"
    WEB_SEARCH = "web_search"


class QueryClassifier:
    """
    Queryを分類する

    Phase1:
      ルールベース

    Phase2:
      LLM Classifierへ置換
    """

    CODE_KEYWORDS = {
        "python",
        "fastapi",
        "docker",
        "sql",
        "sqlalchemy",
        "postgres",
        "postgresql",
        "api",
        "uvicorn",
        "uv",
        "コード",
        "ソースコード",
        "実装",
        "設計",
        "リファクタリング",
        "バグ",
        "エラー",
        "例外",
    }

    RESEARCH_KEYWORDS = {
        "論文",
        "academic",
        "paper",
        "openalex",
        "arxiv",
        "研究",
        "ジャーナル",
    }

    WEB_SEARCH_KEYWORDS = {
        "検索",
        "調査",
        "ニュース",
        "最新",
        "何が起きた",
        "価格",
        "株価",
        "金価格",
        "金利",
        "経済見通し",
    }

    def classify(
        self,
        query: str,
    ) -> QueryCategory:

        normalized_query = query.lower()

        if self._contains_keyword(
            normalized_query,
            self.CODE_KEYWORDS,
        ):
            return QueryCategory.CODE

        if self._contains_keyword(
            normalized_query,
            self.RESEARCH_KEYWORDS,
        ):
            return QueryCategory.RESEARCH

        if self._contains_keyword(
            normalized_query,
            self.WEB_SEARCH_KEYWORDS,
        ):
            return QueryCategory.WEB_SEARCH

        return QueryCategory.GENERAL

    @staticmethod
    def _contains_keyword(
        query: str,
        keywords: set[str],
    ) -> bool:

        return any(
            keyword.lower() in query
            for keyword in keywords
        )