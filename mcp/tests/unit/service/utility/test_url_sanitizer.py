"""
make mcp-test-file tests/unit/service/utility/test_url_sanitizer.py
"""

import unittest
from research_agent_mcp.services.utility.url_sanitizer import UrlSanitizer


class TestUrlSanitizer(unittest.TestCase):
    def test_sanitize_report_cases(self) -> None:
        """異常URLの正規化テスト（括弧やMarkdown記法の除去）"""
        cases = [
            ("[https://arxiv.org", "https://arxiv.org"),
            ("[https://doi.org", "https://doi.org"),
        ]
        for raw_url, expected in cases:
            with self.subTest(raw_url=raw_url):
                self.assertEqual(UrlSanitizer.sanitize(raw_url), expected)

    def test_is_valid_cases(self) -> None:
        """有効なURLおよび無効なURLの判定テスト"""
        self.assertTrue(UrlSanitizer.is_valid("https://example.com"))
        self.assertFalse(UrlSanitizer.is_valid("javascript:alert(1)"))
