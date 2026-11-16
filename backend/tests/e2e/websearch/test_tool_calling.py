from ollama import Message

from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService


async def test_qwen_generates_websearch_tool_call() -> None:
    llm = LLMService()
    mcp = MCPService()

    tool = await mcp.search_tool()

    response = await llm.chat(
        [
            Message(
                role="user",
                content="FastMCPの最新情報を検索してください",
            )
        ],
        [tool],
    )

    assert response.tool_calls is not None
    assert len(response.tool_calls) > 0

    tool_call = response.tool_calls[0]

    assert tool_call.function.name == "websearch"