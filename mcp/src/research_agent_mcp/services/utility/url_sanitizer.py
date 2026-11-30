import re
from urllib.parse import urlparse


class UrlSanitizer:
    """URL文字列の汎用的な正規化および構文検証を行うユーティリティ"""

    _ALLOWED_SCHEMES = frozenset({"http", "https"})
    _WRAPPER_CHARS = "[]()<>'\" \t\n\r"

    @classmethod
    def sanitize(cls, url: str) -> str:
        """
        前後の空白・括弧・クォートおよび不正な制御文字を除去する。
        """
        if not isinstance(url, str):
            return ""

        # URL内部に紛れ込んだ改行・タブを除去
        cleaned = re.sub(r"[\r\n\t]", "", url)
        # 外側の空白・括弧・クォートをまとめて剥離
        cleaned = cleaned.strip(cls._WRAPPER_CHARS)
        return cleaned

    @classmethod
    def is_valid(
        cls,
        url: str,
        allowed_schemes: frozenset[str] | set[str] | None = None,
    ) -> bool:
        """
        有効なURL構造（スキーム・ホスト名・空白なし）を持つか検証する。
        """
        if not url or any(ch.isspace() for ch in url):
            return False

        schemes = (
            cls._ALLOWED_SCHEMES
            if allowed_schemes is None
            else {s.lower() for s in allowed_schemes}
        )

        try:
            parsed = urlparse(url)
        except ValueError:
            return False

        return (
            parsed.scheme.lower() in schemes
            and bool(parsed.netloc)
        )
