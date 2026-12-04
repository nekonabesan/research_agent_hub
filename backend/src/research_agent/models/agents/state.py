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
    metadata: JsonObject | None = None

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
