"""
make mcp-test-file tests/unit/service/utility/test_link_extractor.py
"""

import unittest

from research_agent_mcp.services.utility.link_extractor import (
    LinkExtractor,
)


class TestLinkExtractor(unittest.TestCase):

    def test_extract_links(self) -> None:
        html = """
        <html>
        <body>
            <a href="https://example.com/page1">Link 1</a>
            <a href="/page2">Link 2</a>
            <a href="#fragment">Link 3</a>
        </body>
        </html>
        """

        base_url = "https://example.com"

        expected = [
            "https://example.com/page1",
            "https://example.com/page2",
        ]

        self.assertEqual(
            LinkExtractor.extract_links(
                html,
                base_url,
            ),
            expected,
        )

    def test_extract_links_deduplicate(self) -> None:
        html = """
        <html>
        <body>
            <a href="/page1">Link 1</a>
            <a href="/page1">Link 2</a>
        </body>
        </html>
        """

        self.assertEqual(
            LinkExtractor.extract_links(
                html,
                "https://example.com",
            ),
            [
                "https://example.com/page1",
            ],
        )

    def test_extract_links_by_extensions_pdf(self) -> None:
        html = """
        <html>
        <body>
            <a href="/paper.pdf">PDF</a>
            <a href="/image.png">Image</a>
            <a href="/doc.pdf?download=true">PDF2</a>
        </body>
        </html>
        """

        self.assertEqual(
            LinkExtractor.extract_links_by_extensions(
                html,
                "https://example.com",
                (".pdf",),
            ),
            [
                "https://example.com/paper.pdf",
                "https://example.com/doc.pdf?download=true",
            ],
        )

    def test_extract_links_by_extensions_multiple(self) -> None:
        html = """
        <html>
        <body>
            <a href="/image.jpg">jpg</a>
            <a href="/image.png">png</a>
            <a href="/paper.pdf">pdf</a>
        </body>
        </html>
        """

        self.assertEqual(
            LinkExtractor.extract_links_by_extensions(
                html,
                "https://example.com",
                (".jpg", ".png"),
            ),
            [
                "https://example.com/image.jpg",
                "https://example.com/image.png",
            ],
        )

    def test_extract_meta_urls(self) -> None:
        html = """
        <html>
        <head>
            <meta
                name="citation_pdf_url"
                content="/paper.pdf"
            />
            <meta
                property="og:url"
                content="https://example.com/article"
            />
        </head>
        </html>
        """

        self.assertEqual(
            LinkExtractor.extract_meta_urls(
                html,
                "https://example.com",
                (
                    "citation_pdf_url",
                    "og:url",
                ),
            ),
            [
                "https://example.com/paper.pdf",
                "https://example.com/article",
            ],
        )

    def test_extract_meta_urls_deduplicate(self) -> None:
        html = """
        <html>
        <head>
            <meta
                name="citation_pdf_url"
                content="/paper.pdf"
            />
            <meta
                property="citation_pdf_url"
                content="/paper.pdf"
            />
        </head>
        </html>
        """

        self.assertEqual(
            LinkExtractor.extract_meta_urls(
                html,
                "https://example.com",
                ("citation_pdf_url",),
            ),
            [
                "https://example.com/paper.pdf",
            ],
        )

    def test_extract_meta_urls_ignore_non_target(self) -> None:
        html = """
        <html>
        <head>
            <meta
                name="description"
                content="sample"
            />
        </head>
        </html>
        """

        self.assertEqual(
            LinkExtractor.extract_meta_urls(
                html,
                "https://example.com",
                ("citation_pdf_url",),
            ),
            [],
        )