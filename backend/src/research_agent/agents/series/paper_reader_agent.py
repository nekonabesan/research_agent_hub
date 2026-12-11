import logging
import os
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langchain_core.tools.structured import StructuredTool
from langgraph.prebuilt import ToolNode, create_react_agent

from research_agent.agents.output_parser import parse_agent_response
from research_agent.agents.utility.mcp import get_mcp_tools
from research_agent.agents.utility.message_history import format_tool_history
from research_agent.agents.utility.prompt import (
    extract_clean_conversation,
    load_system_prompt,
)
from research_agent.models.agents.state import AgentOutput, JsonObject, ResearchGraphState

logger = logging.getLogger(__name__)

READER_TOOLS = {"get_pdf", "read_container_file"}
MAX_FILE_READ_CHARS = 24000
READER_MAX_TOKENS = 2000
STEP_LIMIT_MESSAGE = "Sorry, need more steps to process this request."


def _trim_paper_content(text: str, max_chars: int = MAX_FILE_READ_CHARS) -> str:
    """参考文献以降をカットし、上限文字数に収める。"""
    for marker in ("\n# References", "\n## References", "\nReferences\n"):
        idx = text.find(marker)
        if idx > 2500:
            text = text[:idx] + "\n\n...(References以降は省略)..."
            break

    if len(text) <= max_chars:
        return text

    head_len = int(max_chars * 0.75)
    tail_len = max_chars - head_len - 50
    return f"{text[:head_len]}\n\n...(中略)...\n\n{text[-tail_len:]}"


class PaperReaderAgent:
    """指定された1本の論文PDFを取得・読解し、構造化サマリーを返すサブエージェント。"""

    def __init__(self, llm: BaseChatModel, mcp_url: str | None = None) -> None:
        self.llm = llm.bind(max_tokens=READER_MAX_TOKENS)
        prompt_dir = Path(__file__).resolve().parent.parent / "system_prompt"
        self.system_prompt = load_system_prompt("paper_reader_agent.md", prompt_dir)
        self.mcp_url = mcp_url or os.getenv("MCP_URL", "http://mcp:9000/mcp")
        self._cached_tools: list[BaseTool] | None = None

    def _wrap_tool(self, tool: BaseTool) -> BaseTool:
        if tool.name != "read_container_file":
            return tool

        async def _bounded_read(**kwargs: Any) -> str:
            return _trim_paper_content(str(await tool.ainvoke(kwargs)))

        return StructuredTool.from_function(
            coroutine=_bounded_read,
            name=tool.name,
            description=tool.description,
            args_schema=tool.args_schema,
        )

    async def _get_tools(self) -> list[BaseTool]:
        if self._cached_tools is not None:
            return self._cached_tools

        tools = await get_mcp_tools(self.mcp_url, READER_TOOLS)
        self._cached_tools = [self._wrap_tool(t) for t in tools]
        return self._cached_tools

    async def run(self, state: ResearchGraphState) -> dict[str, Any]:
        pending = list(state.get("pending_tasks") or [])
        instruction = str(pending[0].get("instruction") or state.get("instruction") or "") if pending else str(state.get("instruction") or "")
        remaining = pending[1:] if pending else []

        conversation = extract_clean_conversation(state.get("request", {}))
        prompt = (
            f"### 読解対象論文（1本のみ）\n{instruction}\n\n"
            f"### ユーザーの最終目的（抽出の観点）\n{conversation}"
        )

        try:
            tools = await self._get_tools()
            agent = create_react_agent(
                model=self.llm,
                tools=ToolNode(tools, handle_tool_errors=(ValueError,)),
                prompt=self.system_prompt,
            )
            result = await agent.ainvoke(
                {"messages": [HumanMessage(content=prompt)]},
                config={"recursion_limit": 8},
            )

            raw_output = str(result["messages"][-1].content)
            metadata: JsonObject | None = None
            if raw_output.strip() == STEP_LIMIT_MESSAGE:
                summary = "ステップ上限により論文読解を中断しました。"
                content = f"{summary}\n{format_tool_history(result['messages'])}"
                metadata = {"status": "incomplete", "reason": "step_limit"}
            else:
                summary, content = parse_agent_response(raw_output)

            return {
                "events": [{"agent": "paper_reader", "summary": summary}],
                "agent_outputs": [
                    AgentOutput(
                        agent_type="paper_reader",
                        content=content,
                        summary=summary,
                        metadata=metadata,
                    )
                ],
                "pending_tasks": remaining,
                "agent_type": "paper_reader",
                "current_node": "paper_reader_agent",
                "error": None,
            }
        except Exception as error:
            logger.exception("PaperReaderAgentの実行中にエラーが発生しました")
            return {
                "pending_tasks": remaining,
                "agent_type": "paper_reader",
                "current_node": "paper_reader_agent",
                "error": {
                    "code": "paper_reader_failed",
                    "message": str(error),
                    "status": 500,
                    "retryable": True,
                },
            }
