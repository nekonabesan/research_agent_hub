from langchain_core.messages import (
    BaseMessage, 
    ToolMessage
)

def format_tool_history(
    messages: list[BaseMessage]
) -> str:
    """
    ステップ上限到達時のフォールバック用にToolMessageのみを簡易要約
    
    Args:
        messages: エージェントのメッセージ履歴のリスト。

    Returns:
        ToolMessageのみを簡易要約した文字列。
    """
    records = [
        f"- {msg.name or 'tool'}: {str(msg.content)[:500]}"
        for msg in messages
        if isinstance(msg, ToolMessage)
    ]
    return "\n".join(records) if records else "ツール実行履歴はありません。"