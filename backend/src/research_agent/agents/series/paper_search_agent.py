import json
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
from research_agent.agents.utility.mcp import extract_mcp_text, get_mcp_tools
from research_agent.agents.utility.prompt import (
    extract_clean_conversation,
    load_system_prompt,
)
from research_agent.models.agents.state import AgentOutput, ResearchGraphState

logger = logging.getLogger(__name__)

SEARCH_TOOLS = {"search_papers"}
MAX_SEARCH_PAPERS = 15
SEARCH_MAX_TOKENS = 1500


def _compact_search_result(raw_result: Any) -> str:
    """検索結果からPDFがある論文を優先し、件数と項目を絞ってJSON化する。"""
    text = extract_mcp_text(raw_result)
    try:
        papers = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"search_papersの結果がJSONではありません: {text[:200]}") from error

    if not isinstance(papers, list):
        raise ValueError("search_papersの結果が配列ではありません")

    ordered = sorted(papers, key=lambda p: not bool(p.get("pdf_url")))
    selected = [
        {
            "title": p.get("title"),
            "pdf_url": p.get("pdf_url"),
            "year": p.get("year"),
            "doi": p.get("doi"),
            "abstract": (p.get("abstract") or "")[:200],
        }
        for p in ordered[:MAX_SEARCH_PAPERS]
        if isinstance(p, dict)
    ]
    return json.dumps(
        {"total": len(papers), "returned": len(selected), "papers": selected},
        ensure_ascii=False,
    )


class PaperSearchAgent:
    """論文検索と候補リストアップのみを担当する軽量エージェント。"""

    def __init__(self, llm: BaseChatModel, mcp_url: str | None = None) -> None:
        self.llm = llm.bind(max_tokens=SEARCH_MAX_TOKENS)
        prompt_dir = Path(__file__).resolve().parent.parent / "system_prompt"
        self.system_prompt = load_system_prompt("paper_search_agent.md", prompt_dir)
        self.mcp_url = mcp_url or os.getenv("MCP_URL", "http://mcp:9000/mcp")
        self._cached_tools: list[BaseTool] | None = None

    async def _get_tools(self) -> list[BaseTool]:
        if self._cached_tools is not None:
            return self._cached_tools

        raw_tools = await get_mcp_tools(self.mcp_url, SEARCH_TOOLS)
        wrapped: list[BaseTool] = []
        for tool in raw_tools:
            async def _bounded_search(**kwargs: Any) -> str:
                return _compact_search_result(await tool.ainvoke(kwargs))

            wrapped.append(
                StructuredTool.from_function(
                    coroutine=_bounded_search,
                    name=tool.name,
                    description=tool.description,
                    args_schema=tool.args_schema,
                )
            )
        self._cached_tools = wrapped
        return wrapped

    async def run(self, state: ResearchGraphState) -> dict[str, Any]:
        pending = list(state.get("pending_tasks") or [])
        instruction = str(pending[0].get("instruction") or state.get("instruction") or "") if pending else str(state.get("instruction") or "")
        remaining = pending[1:] if pending else []

        conversation = extract_clean_conversation(state.get("request", {}))
        prompt = f"### 検索指示\n{instruction}\n\n### 背景\n{conversation}"

        try:
            tools = await self._get_tools()
            agent = create_react_agent(
                model=self.llm,
                tools=ToolNode(tools, handle_tool_errors=(ValueError,)),
                prompt=self.system_prompt,
            )
            result = await agent.ainvoke(
                {"messages": [HumanMessage(content=prompt)]},
                config={"recursion_limit": 6},
            )
            summary, content = parse_agent_response(str(result["messages"][-1].content))
            return {
                "events": [{"agent": "paper_search", "summary": summary}],
                "agent_outputs": [
                    AgentOutput(agent_type="paper_search", content=content, summary=summary)
                ],
                "pending_tasks": remaining,
                "agent_type": "paper_search",
                "current_node": "paper_search_agent",
                "error": None,
            }
        except Exception as error:
            logger.exception("PaperSearchAgentの実行中にエラーが発生しました")
            return {
                "pending_tasks": remaining,
                "agent_type": "paper_search",
                "current_node": "paper_search_agent",
                "error": {
                    "code": "paper_search_failed",
                    "message": str(error),
                    "status": 500,
                    "retryable": True,
                },
            }
