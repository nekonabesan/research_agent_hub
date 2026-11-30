from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from research_agent_mcp.services.utility.url_sanitizer import UrlSanitizer


class LinkExtractor:
    """HTMLから汎用的にURL・リンク・メタデータを抽出するユーティリティ"""

    @staticmethod
    def _normalize_and_filter(
        raw_urls: list[str],
        base_url: str,
        allowed_schemes: frozenset[str] | set[str] | None = None,
    ) -> list[str]:
        """相対URLを絶対URLに解決し、正規化・有効性検証・順序保持の重複排除を行う"""
        seen: set[str] = set()
        results: list[str] = []

        for raw in raw_urls:
            sanitized = UrlSanitizer.sanitize(raw)
            if not sanitized or sanitized.startswith("#"):
                continue

            absolute_url = urljoin(base_url, sanitized)
            if not UrlSanitizer.is_valid(
                absolute_url, allowed_schemes=allowed_schemes
            ):
                continue

            if absolute_url not in seen:
                seen.add(absolute_url)
                results.append(absolute_url)

        return results

    @classmethod
    def extract_links(
        cls,
        html: str,
        base_url: str,
        allowed_schemes: frozenset[str] | set[str] | None = None,
    ) -> list[str]:
        """HTML内の <a> タグから重複排除済みの絶対URL一覧を抽出する"""
        soup = BeautifulSoup(html, "html.parser")
        raw_hrefs = [
            str(tag["href"])
            for tag in soup.find_all("a", href=True)
        ]
        return cls._normalize_and_filter(
            raw_hrefs,
            base_url=base_url,
            allowed_schemes=allowed_schemes,
        )

    @classmethod
    def extract_links_by_extensions(
        cls,
        html: str,
        base_url: str,
        extensions: tuple[str, ...] | set[str],
    ) -> list[str]:
        """
        指定された拡張子（例: ('.pdf',), ('.png', '.jpg'), ('.zip',)）を持つリンクを抽出する。
        クエリパラメータやフラグメントが付与されたURLにも対応する。
        """
        normalized_exts = tuple(
            ext.lower() if ext.startswith(".") else f".{ext.lower()}"
            for ext in extensions
        )
        all_links = cls.extract_links(html, base_url)

        return [
            link
            for link in all_links
            if urlparse(link).path.lower().endswith(normalized_exts)
        ]

    @classmethod
    def extract_meta_urls(
        cls,
        html: str,
        base_url: str,
        meta_names: tuple[str, ...] | set[str],
    ) -> list[str]:
        """
        指定された name 属性を持つ <meta> タグ（例: 'citation_pdf_url', 'og:url'）から
        URL一覧を抽出する。
        """
        target_names = {name.lower() for name in meta_names}
        soup = BeautifulSoup(html, "html.parser")
        raw_contents: list[str] = []

        for tag in soup.find_all("meta", content=True):
            name_attr = str(tag.get("name", "")).lower()
            prop_attr = str(tag.get("property", "")).lower()
            if name_attr in target_names or prop_attr in target_names:
                raw_contents.append(str(tag["content"]))

        return cls._normalize_and_filter(raw_contents, base_url=base_url)
