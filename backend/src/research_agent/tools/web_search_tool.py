from dataclasses import dataclass


@dataclass
class WebSearchResult:
    query: str
    content: str


class WebSearchTool:
    """
    Phase1:
        ダミー実装

    Phase2:
        Web検索API接続

    Phase3:
        検索結果をLLMへ渡して要約
    """

    def search(
        self,
        query: str,
    ) -> WebSearchResult:

        return WebSearchResult(
            query=query,
            content=(
                f"WebSearchTool selected. "
                f"query='{query}' "
                f"(not implemented yet)"
            ),
        )