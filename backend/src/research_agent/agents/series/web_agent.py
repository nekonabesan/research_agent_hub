import logging
import os
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langchain_core.tools.structured import StructuredTool
from langgraph.prebuilt import create_react_agent

from research_agent.agents.output_parser import parse_agent_response
from research_agent.agents.utility.mcp import get_mcp_tools
from research_agent.agents.utility.prompt import (
    extract_clean_conversation,
    load_system_prompt,
)
from research_agent.models.agents.state import AgentOutput, ResearchGraphState

logger = logging.getLogger(__name__)

ALLOWED_WEB_TOOLS = {"websearch"}
MAX_WEB_SEARCH_CHARS = 8000
WORKER_MAX_TOKENS = 1200


class WebAgent:
    """直列実行グラフ用Web調査エージェント。"""

    def __init__(self, llm: BaseChatModel, mcp_url: str | None = None) -> None:
        self.llm = llm.bind(max_tokens=WORKER_MAX_TOKENS)
        prompt_dir = Path(__file__).resolve().parent.parent / "system_prompt"
        self.system_prompt = load_system_prompt("web_agent.md", prompt_dir)
        self.mcp_url = mcp_url or os.getenv("MCP_URL", "http://mcp:9000/mcp")
        self._cached_tools: list[BaseTool] | None = None

    def _wrap_web_tool(self, tool: BaseTool) -> BaseTool:
        """websearch結果がコンテキストを圧迫しないよう上限文字数でトリミングする。"""
        async def _bounded_web_tool(**kwargs: Any) -> str:
            text = str(await tool.ainvoke(kwargs))
            if len(text) <= MAX_WEB_SEARCH_CHARS:
                return text
            return text[:MAX_WEB_SEARCH_CHARS] + "\n...(以降の検索結果は省略)"

        return StructuredTool.from_function(
            coroutine=_bounded_web_tool,
            name=tool.name,
            description=tool.description,
            args_schema=tool.args_schema,
        )

    async def _get_web_tools(self) -> list[BaseTool]:
        if self._cached_tools is not None:
            return self._cached_tools

        tools = await get_mcp_tools(self.mcp_url, ALLOWED_WEB_TOOLS)
        self._cached_tools = [self._wrap_web_tool(t) for t in tools]
        return self._cached_tools

    def _build_prompt(self, state: ResearchGraphState, instruction: str) -> str:
        conversation = extract_clean_conversation(state.get("request", {}))
        sections = [
            f"### 調査指示\n{instruction}" if instruction else "",
            f"### 背景（直近のユーザー質問）\n{conversation}",
        ]
        agent_outputs = state.get("agent_outputs", [])
        if agent_outputs:
            history = "\n".join(
                f"- [{out.agent_type}] {out.get_summary(max_chars=400)}"
                for out in agent_outputs
            )
            sections.append(f"### 既知の調査結果（重複検索の回避用）\n{history}")

        return "\n\n".join(filter(None, sections))

    async def run(self, state: ResearchGraphState) -> dict[str, Any]:
        pending = list(state.get("pending_tasks") or [])
        instruction = str(pending[0].get("instruction") or state.get("instruction") or "") if pending else str(state.get("instruction") or "")
        remaining = pending[1:] if pending else []

        prompt = self._build_prompt(state, instruction)

        try:
            web_tools = await self._get_web_tools()
            agent = create_react_agent(
                model=self.llm,
                tools=web_tools,
                prompt=self.system_prompt,
            )
            result = await agent.ainvoke(
                {"messages": [HumanMessage(content=prompt)]},
                config={"recursion_limit": 6},
            )
            summary, content = parse_agent_response(str(result["messages"][-1].content))
            return {
                "events": [{"agent": "web", "summary": summary}],
                "agent_outputs": [
                    AgentOutput(agent_type="web", content=content, summary=summary)
                ],
                "pending_tasks": remaining,
                "agent_type": "web",
                "current_node": "web_agent",
                "error": None,
            }
        except Exception as error:
            logger.exception("Series WebAgentの実行中にエラーが発生しました")
            return {
                "pending_tasks": remaining,
                "agent_type": "web",
                "current_node": "web_agent",
                "error": {
                    "code": "web_agent_failed",
                    "message": str(error),
                    "status": 500,
                    "retryable": True,
                },
            }
