from typing import Any
from collections.abc import Collection

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

def extract_mcp_text(result: Any) -> str:
    """
    MCPツールの標準的な返却値からテキストを取り出す
    """
    if isinstance(result, str):
        return result
    if isinstance(result, list) and result and isinstance(result[0], dict):
        return str(result[0].get("text", ""))
    raise ValueError("MCPツールの返却形式が不正です")

async def get_mcp_tools(
    mcp_url: str,
    allowed_tools: Collection[str],
) -> list[BaseTool]:
    """
    MCPサーバーからツールを取得し、許可リストに含まれるものだけを返す。
    """
    client = MultiServerMCPClient(
        {
            "research_mcp": {
                "url": mcp_url,
                "transport": "streamable_http",
            }
        }
    )
    all_tools = await client.get_tools()
    tools = [tool for tool in all_tools if tool.name in allowed_tools]
    if not tools:
        raise RuntimeError(f"有効なMCPツールが取得できませんでした: {mcp_url}")
    return tools