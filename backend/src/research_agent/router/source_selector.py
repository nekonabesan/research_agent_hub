from enum import Enum

from research_agent.router.query_classifier import QueryCategory


class SourceType(str, Enum):
    OLLAMA = "ollama"
    WEB_SEARCH = "web_search"
    OPENALEX = "openalex"
    MCP = "mcp"


class SourceSelector:
    """
    QueryCategoryから利用ソースを決定する

    Phase1:
        固定ルールベース

    Phase2:
        複数ソース選択対応

    Phase3:
        Agentによる動的選択
    """

    SOURCE_MAPPING = {
        QueryCategory.GENERAL: SourceType.OLLAMA,
        QueryCategory.CODE: SourceType.OLLAMA,
        QueryCategory.RESEARCH: SourceType.OPENALEX,
        QueryCategory.WEB_SEARCH: SourceType.WEB_SEARCH,
    }

    def select(
        self,
        category: QueryCategory,
    ) -> SourceType:

        return self.SOURCE_MAPPING.get(
            category,
            SourceType.OLLAMA,
        )
