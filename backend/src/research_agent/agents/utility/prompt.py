import json
from pathlib import Path
from typing import Any

MAX_HISTORY_MESSAGES = 6
MAX_MESSAGE_CHARS = 1200

def load_system_prompt(
    filename: str,
    prompt_dir: Path
) -> str:
    """
    agents/system_prompt 配下のMarkdownファイルを読み込む。
    
    """
    prompt_path = prompt_dir / filename
    if not prompt_path.is_file():
        raise FileNotFoundError(f"システムプロンプトファイルが見つかりません: {prompt_path}")

    content = prompt_path.read_text(encoding="utf-8").strip()
    if not content:
        raise ValueError(f"システムプロンプトファイルが空です: {prompt_path}")

    return content


def extract_clean_conversation(request: dict[str, Any]) -> str:
    """
    request辞書から不要なtoolsスキーマやメタデータを除外し、直近の会話履歴のみを抽出する。
    """
    messages = request.get("messages")
    if not isinstance(messages, list) or not messages:
        filtered = {k: v for k, v in request.items() if k != "tools"}
        return json.dumps(filtered, ensure_ascii=False)[:3000]

    recent = messages[-MAX_HISTORY_MESSAGES:]
    lines: list[str] = []
    for msg in recent:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role", "user"))
        content = msg.get("content", "")
        if isinstance(content, list):
            text_parts = [
                str(part.get("text", ""))
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            ]
            content_str = "\n".join(text_parts)
        else:
            content_str = str(content or "")

        if not content_str.strip():
            continue
        if len(content_str) > MAX_MESSAGE_CHARS:
            content_str = content_str[:MAX_MESSAGE_CHARS] + "...(省略)"
        lines.append(f"[{role}]: {content_str}")

    return "\n".join(lines) if lines else "(空のメッセージ)"