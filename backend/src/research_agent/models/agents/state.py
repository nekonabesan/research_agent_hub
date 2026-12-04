from dataclasses import dataclass
from typing import Literal, TypedDict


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
    metadata: JsonObject | None = None


class ResearchGraphState(TypedDict):
    request: dict[str, object]
    events: list[dict[str, object]]
    error: GraphError | None
    agent_type: AgentType
    current_node: str
    route: RouteType
    tool_budget: int
    agent_outputs: list[AgentOutput]
