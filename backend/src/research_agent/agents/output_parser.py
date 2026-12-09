import re


_SUMMARY_PATTERN = re.compile(r"<summary>\s*(.*?)\s*</summary>", re.DOTALL | re.IGNORECASE)
_CONTENT_PATTERN = re.compile(r"<content>\s*(.*?)\s*</content>", re.DOTALL | re.IGNORECASE)


def parse_agent_response(
    raw_text: str,
    fallback_summary_chars: int = 350,
) -> tuple[str, str]:
    """
    LLMの応答から <summary> と <content> を抽出する。
    タグが見つからない場合はフォールバックとして全文を content とし、先頭+末尾から summary を生成する。
    """
    summary_match = _SUMMARY_PATTERN.search(raw_text)
    content_match = _CONTENT_PATTERN.search(raw_text)

    if content_match:
        content = content_match.group(1).strip()
    else:
        # <content> タグがない場合は <summary> ブロックを除いた残りを詳細本文とする
        content = _SUMMARY_PATTERN.sub("", raw_text).strip() or raw_text.strip()

    if summary_match:
        summary = summary_match.group(1).strip()
    else:
        if len(content) <= fallback_summary_chars:
            summary = content
        else:
            head = content[:200]
            tail = content[-120:]
            summary = f"{head}\n...(中略)...\n{tail}"

    return summary, content
