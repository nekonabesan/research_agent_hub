import operator
from dataclasses import dataclass
from typing import Annotated, Literal, NotRequired, TypedDict


AgentType = Literal[
    "supervisor",
    "research",
    "web",
    "direct",
    "finalize",
]

RouteType = Literal[
    "research",
    "web",
    "direct",
]


class GraphError(TypedDict):
    code: str
    message: str
    status: int
    retryable: bool


JsonValue = (
    str | int | float | bool | None
)

JsonObject = dict[str, JsonValue]


@dataclass(slots=True)
class AgentOutput:
    agent_type: AgentType
    content: str
    summary: str = ""
    metadata: JsonObject | None = None
    # summaryが空の場合はcontentから要約を生成する。
    def get_summary(
        self, 
        max_chars: int = 400
    ) -> str:
        """他の調査エージェントやSupervisor向けの短い要約を返す。"""
        # summaryが設定されている場合は、指定文字数に切り詰めて返す。
        if self.summary.strip():
            return self.summary.strip()[:max_chars]
        # summaryが空の場合のフォールバック（先頭と末尾を残して中略）
        if len(self.content) <= max_chars:
            return self.content
        head_len = max_chars // 2
        tail_len = max_chars - head_len - 15
        return f"{self.content[:head_len]}\n...(中略)...\n{self.content[-tail_len:]}"


def _last_value[T](old: T, new: T) -> T:
    return new

class ResearchGraphState(TypedDict):
    request: dict[str, object]
    events: Annotated[list[dict[str, object]], operator.add]
    error: Annotated[GraphError | None, _last_value]
    agent_type: Annotated[AgentType, _last_value]
    current_node: Annotated[str, _last_value]
    route: RouteType
    tool_budget: int
    agent_outputs: Annotated[list[AgentOutput], operator.add]
    instruction: NotRequired[str]
    pending_tasks: NotRequired[list[dict[str, str]]]
