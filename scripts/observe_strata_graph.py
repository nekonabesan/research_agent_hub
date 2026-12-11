#!/usr/bin/env python3
"""Collect one bounded LangGraph/Strata trace without changing application code."""

from __future__ import annotations

import argparse
import ast
import asyncio
import inspect
import json
import logging
import sys
import time
import uuid
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


BACKEND_SRC = Path("/app/src")
if not BACKEND_SRC.is_dir():
    BACKEND_SRC = Path.cwd() / "backend" / "src"
sys.path.insert(0, str(BACKEND_SRC))

from langchain_core.callbacks import BaseCallbackHandler
from langgraph.checkpoint.memory import InMemorySaver
from ollama import Message

from research_agent.agents.graph import ResearchGraph
from research_agent.agents.series.graph import SeriesResearchGraph
from research_agent.agents.llm_factory import create_llm
from research_agent.config.settings import settings
from research_agent.models.openai_chat import ChatCompletionRequest, ChatMessage
from research_agent.services.chat_service import SYSTEM_PROMPT
from research_agent.services.completion_service import CompletionService
from research_agent.services.llm_service import LLMService
from research_agent.services.mcp_service import MCPService
from research_agent.services.tool_context import ToolContextStore


CURRENT_STAGE = "startup"


def set_stage(value: str) -> None:
    global CURRENT_STAGE
    CURRENT_STAGE = value


def message_text(message: Any) -> str:
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    return json.dumps(content, ensure_ascii=False, default=str)


def graph_node(metadata: Any, tags: Any) -> str:
    if isinstance(metadata, dict) and metadata.get("langgraph_node"):
        return str(metadata["langgraph_node"])
    for tag in tags or []:
        if isinstance(tag, str) and tag.startswith("langgraph_node:"):
            return tag.partition(":")[2]
    return "unknown"


def request_from_prompt(text: str) -> dict[str, Any] | None:
    markers = (
        "### ユーザーリクエスト\n",
        "### 元のユーザーリクエスト\n",
        "### 全体のユーザーリクエスト\n",
    )
    for marker in markers:
        start = text.find(marker)
        if start < 0:
            continue
        payload = text[start + len(marker) :]
        end = payload.find("\n\n###")
        if end >= 0:
            payload = payload[:end]
        for parser in (json.loads, ast.literal_eval):
            try:
                value = parser(payload)
            except (ValueError, SyntaxError, TypeError):
                continue
            if isinstance(value, dict):
                return value
    return None


def duplicate_payload_chars(request: dict[str, Any] | None) -> int:
    if request is None:
        return 0

    occurrences: dict[str, Counter[str]] = {
        "messages": Counter(),
        "tools": Counter(),
    }

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "messages" and isinstance(child, list):
                    for item in child:
                        if isinstance(item, dict) and item.get("role") == "user":
                            canonical = json.dumps(
                                item, sort_keys=True, ensure_ascii=False, default=str
                            )
                            occurrences["messages"][canonical] += 1
                elif key == "tools" and isinstance(child, list):
                    for item in child:
                        canonical = json.dumps(
                            item, sort_keys=True, ensure_ascii=False, default=str
                        )
                        occurrences["tools"][canonical] += 1
                visit(child)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(request)
    duplicates = 0
    for kind, counts in occurrences.items():
        for canonical, count in counts.items():
            if count > 1:
                duplicates += (count - 1) * len(canonical)
    return duplicates


def usage_values(response: Any) -> tuple[int | None, int | None]:
    input_tokens: int | None = None
    output_tokens: int | None = None
    llm_output = getattr(response, "llm_output", None) or {}
    token_usage = llm_output.get("token_usage", {}) if isinstance(llm_output, dict) else {}
    if isinstance(token_usage, dict):
        input_tokens = token_usage.get("prompt_tokens", token_usage.get("input_tokens"))
        output_tokens = token_usage.get(
            "completion_tokens", token_usage.get("output_tokens")
        )

    for generations in getattr(response, "generations", []):
        for generation in generations:
            message = getattr(generation, "message", None)
            metadata = getattr(message, "usage_metadata", None)
            if isinstance(metadata, dict):
                input_tokens = metadata.get("input_tokens", input_tokens)
                output_tokens = metadata.get("output_tokens", output_tokens)
            if input_tokens is not None and output_tokens is not None:
                return int(input_tokens), int(output_tokens)
    return (
        int(input_tokens) if input_tokens is not None else None,
        int(output_tokens) if output_tokens is not None else None,
    )


class TraceCallbacks(BaseCallbackHandler):
    def __init__(self) -> None:
        self.started_at = time.perf_counter()
        self.calls: dict[str, dict[str, Any]] = {}
        self.node_intervals: dict[str, list[tuple[float, float]]] = defaultdict(list)
        self.node_invocations: Counter[str] = Counter()
        self.node_usage: dict[str, dict[str, Any]] = defaultdict(
            lambda: {
                "calls": 0,
                "prompt_chars": 0,
                "duplicate_payload_chars": 0,
                "input_tokens": 0,
                "input_token_reports": 0,
                "output_tokens": 0,
                "output_token_reports": 0,
                "tool_calls": 0,
                "tool_names": Counter(),
                "durations_seconds": [],
                "first_token_latencies_seconds": [],
                "calls_detail": [],
            }
        )
        self.retries = 0
        self.errors = Counter()

    def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: list[list[Any]],
        *,
        run_id: Any,
        parent_run_id: Any = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        flattened = [item for group in messages for item in group]
        text = "\n".join(message_text(item) for item in flattened)
        node = graph_node(metadata, tags)
        self.calls[str(run_id)] = {
            "node": node,
            "sequence": len(self.calls) + 1,
            "started": time.perf_counter(),
            "prompt_chars": len(text),
            "duplicate_payload_chars": duplicate_payload_chars(
                request_from_prompt(text)
            ),
            "first_token_at": None,
        }

    def on_llm_new_token(
        self,
        token: str,
        *,
        run_id: Any,
        **kwargs: Any,
    ) -> None:
        call = self.calls.get(str(run_id))
        if call is not None and call["first_token_at"] is None:
            call["first_token_at"] = time.perf_counter()

    def on_llm_end(
        self,
        response: Any,
        *,
        run_id: Any,
        parent_run_id: Any = None,
        **kwargs: Any,
    ) -> None:
        call = self.calls.get(str(run_id))
        if call is None:
            return
        elapsed = time.perf_counter() - call["started"]
        node = call["node"]
        metrics = self.node_usage[node]
        metrics["calls"] += 1
        metrics["prompt_chars"] += call["prompt_chars"]
        metrics["duplicate_payload_chars"] += call["duplicate_payload_chars"]
        metrics["durations_seconds"].append(round(elapsed, 4))
        if call["first_token_at"] is not None:
            metrics["first_token_latencies_seconds"].append(
                round(call["first_token_at"] - call["started"], 4)
            )

        input_tokens, output_tokens = usage_values(response)
        call_tool_names: Counter[str] = Counter()
        if input_tokens is not None:
            metrics["input_tokens"] += input_tokens
            metrics["input_token_reports"] += 1
        if output_tokens is not None:
            metrics["output_tokens"] += output_tokens
            metrics["output_token_reports"] += 1

        for generations in getattr(response, "generations", []):
            for generation in generations:
                message = getattr(generation, "message", None)
                for tool_call in getattr(message, "tool_calls", []) or []:
                    name = tool_call.get("name", "unknown")
                    metrics["tool_calls"] += 1
                    metrics["tool_names"][name] += 1
                    call_tool_names[name] += 1
        metrics["calls_detail"].append(
            {
                "sequence": call["sequence"],
                "prompt_chars": call["prompt_chars"],
                "duplicate_payload_chars": call["duplicate_payload_chars"],
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "duration_seconds": round(elapsed, 4),
                "first_token_latency_seconds": round(
                    call["first_token_at"] - call["started"], 4
                )
                if call["first_token_at"] is not None
                else None,
                "tool_calls": dict(call_tool_names),
            }
        )

    def on_llm_error(
        self,
        error: BaseException,
        *,
        run_id: Any,
        parent_run_id: Any = None,
        **kwargs: Any,
    ) -> None:
        call = self.calls.get(str(run_id), {})
        self.errors[call.get("node", "unknown")] += 1

    def on_retry(self, retry_state: Any, **kwargs: Any) -> None:
        self.retries += 1

    def node_summary(self) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for node, metrics in self.node_usage.items():
            result[node] = {
                "llm_calls": metrics["calls"],
                "prompt_chars": metrics["prompt_chars"],
                "duplicate_payload_chars": metrics["duplicate_payload_chars"],
                "duplicate_pct_of_prompt_chars": round(
                    100 * metrics["duplicate_payload_chars"] / metrics["prompt_chars"],
                    2,
                )
                if metrics["prompt_chars"]
                else 0,
                "input_tokens": metrics["input_tokens"]
                if metrics["input_token_reports"]
                else None,
                "input_token_reports": metrics["input_token_reports"],
                "output_tokens": metrics["output_tokens"]
                if metrics["output_token_reports"]
                else None,
                "output_token_reports": metrics["output_token_reports"],
                "tool_calls": metrics["tool_calls"],
                "tool_names": dict(metrics["tool_names"]),
                "llm_durations_seconds": metrics["durations_seconds"],
                "first_token_latencies_seconds": metrics[
                    "first_token_latencies_seconds"
                ],
                "calls_detail": sorted(
                    metrics["calls_detail"], key=lambda item: item["sequence"]
                ),
            }
        return result

    def started_calls(self) -> dict[str, int]:
        return dict(Counter(call["node"] for call in self.calls.values()))


class TimedMemorySaver:
    def __init__(self, saver: Any) -> None:
        self.saver = saver
        self.calls: Counter[str] = Counter()
        self.seconds: Counter[str] = Counter()
        self._instrument()

    def _instrument(self) -> None:
        for name in ("aget_tuple", "aput", "aput_writes"):
            original = getattr(self.saver, name, None)
            if original is None:
                continue
            if inspect.iscoroutinefunction(original):
                async def timed_async(
                    *args: Any,
                    _name: str = name,
                    _original: Any = original,
                    **kwargs: Any,
                ) -> Any:
                    start = time.perf_counter()
                    try:
                        return await _original(*args, **kwargs)
                    finally:
                        self.calls[_name] += 1
                        self.seconds[_name] += time.perf_counter() - start

                setattr(self.saver, name, timed_async)
            else:
                def timed_sync(
                    *args: Any,
                    _name: str = name,
                    _original: Any = original,
                    **kwargs: Any,
                ) -> Any:
                    start = time.perf_counter()
                    try:
                        return _original(*args, **kwargs)
                    finally:
                        self.calls[_name] += 1
                        self.seconds[_name] += time.perf_counter() - start

                setattr(self.saver, name, timed_sync)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.saver, name)

    def summary(self) -> dict[str, Any]:
        return {
            "backend": "in_memory",
            "calls": dict(self.calls),
            "seconds": {key: round(value, 4) for key, value in self.seconds.items()},
            "note": "PostgreSQL checkpointer latency is not measured by this run.",
        }


def max_worker_concurrency(intervals: list[tuple[float, float]]) -> int:
    points: list[tuple[float, int]] = []
    for start, end in intervals:
        points.extend(((start, 1), (end, -1)))
    active = maximum = 0
    for _, delta in sorted(points, key=lambda point: (point[0], point[1])):
        active += delta
        maximum = max(maximum, active)
    return maximum


async def run(
    prompt: str,
    timeout_seconds: int,
    execution_mode: str = "series",
) -> dict[str, Any]:
    from research_agent.models.agents.state import ResearchGraphState

    logging.basicConfig(level=logging.ERROR)
    trace = TraceCallbacks()
    request_started = time.perf_counter()
    set_stage("prepare_mcp_tools")
    completion = ChatCompletionRequest(
        model=settings.llm_model,
        messages=[ChatMessage(role="user", content=prompt)],
        stream=True,
    )
    completion_service = CompletionService(
        LLMService(),
        MCPService(),
        ToolContextStore(),
    )
    messages, tools = await completion_service.prepare(completion)
    prepared_at = time.perf_counter()

    set_stage("initialize_graph")
    saver = TimedMemorySaver(InMemorySaver())
    #graph_builder = ResearchGraph(llm=create_llm(), checkpointer=saver.saver)
    if execution_mode == "parallel":
        graph_builder: Any = ResearchGraph(llm=create_llm(), checkpointer=saver.saver)
    else:
        graph_builder = SeriesResearchGraph(llm=create_llm(), checkpointer=saver.saver)
    
    
    
    for node_name in ("supervisor", "research_agent", "web_agent", "finalize"):
        original = getattr(graph_builder, node_name)

        async def timed_node(
            state: ResearchGraphState,
            _node_name: str = node_name,
            _original: Any = original,
        ) -> dict[str, Any]:
            node_started = time.perf_counter()
            try:
                return await _original(state)
            finally:
                trace.node_invocations[_node_name] += 1
                trace.node_intervals[_node_name].append(
                    (node_started, time.perf_counter())
                )

        setattr(graph_builder, node_name, timed_node)
    graph = graph_builder.compile()
    thread_id = f"observe-{uuid.uuid4().hex}"
    initial_state: ResearchGraphState = {
        "request": {
            "completion": completion.model_dump(exclude_none=True),
            "messages": [message.model_dump(exclude_none=True) for message in messages],
            "tools": tools,
        },
        "events": [],
        "error": None,
        "agent_type": "supervisor",
        "current_node": "start",
        "route": "direct",
        "tool_budget": 3,
        "agent_outputs": [],
    }
    config = {
        "configurable": {"thread_id": thread_id},
        "callbacks": [trace],
    }
    graph_started = time.perf_counter()
    set_stage("graph_execution")
    first_custom_at: float | None = None
    first_meaningful_at: float | None = None
    first_update_at: float | None = None
    spawn_counts: list[int] = []
    node_updates: Counter[str] = Counter()
    max_workers_in_update = 0
    final_state: dict[str, Any] | None = None
    stream_events = 0

    graph_timed_out = False
    try:
        async with asyncio.timeout(timeout_seconds):
            async for mode, chunk in graph.astream(
                initial_state,
                config=config,
                stream_mode=["custom", "updates", "values"],
            ):
                now = time.perf_counter()
                if mode == "custom":
                    stream_events += 1
                    if first_custom_at is None:
                        first_custom_at = now
                    if isinstance(chunk, dict):
                        content = str(chunk.get("content", ""))
                        if content.strip() and not content.lstrip().startswith(">"):
                            if first_meaningful_at is None:
                                first_meaningful_at = now
                elif mode == "updates" and isinstance(chunk, dict):
                    if first_update_at is None:
                        first_update_at = now
                    node_updates.update(chunk.keys())
                    current_workers = sum(
                        name in chunk for name in ("research_agent", "web_agent")
                    )
                    max_workers_in_update = max(max_workers_in_update, current_workers)
                    supervisor_update = chunk.get("supervisor")
                    if isinstance(supervisor_update, dict):
                        tasks = supervisor_update.get("pending_tasks")
                        if isinstance(tasks, list):
                            spawn_counts.append(len(tasks))
                elif mode == "values" and isinstance(chunk, dict):
                    final_state = chunk
    except TimeoutError:
        graph_timed_out = True

    finished_at = time.perf_counter()
    set_stage("report")
    worker_intervals = [
        interval
        for node in ("research_agent", "web_agent")
        for interval in trace.node_intervals[node]
    ]
    error = final_state.get("error") if final_state else None
    return {
        "status": "timed_out" if graph_timed_out else "completed",
        "engine": "Strata (configured model)",
        "model": settings.llm_model,
        "prompt_chars": len(prompt),
        "prepared_message_count": len(messages),
        "available_tool_count": len(tools),
        "preparation_seconds": round(prepared_at - request_started, 4),
        "graph_seconds": round(finished_at - graph_started, 4),
        "end_to_end_seconds": round(finished_at - request_started, 4),
        "first_custom_event_seconds": round(first_custom_at - graph_started, 4)
        if first_custom_at
        else None,
        "first_meaningful_content_seconds": round(
            first_meaningful_at - graph_started, 4
        )
        if first_meaningful_at
        else None,
        "first_node_update_seconds": round(first_update_at - graph_started, 4)
        if first_update_at
        else None,
        "stream_events": stream_events,
        "node_updates": dict(node_updates),
        "supervisor_worker_spawn_counts": spawn_counts,
        "max_workers_in_one_update": max_workers_in_update,
        "max_overlapping_worker_nodes": max_worker_concurrency(worker_intervals),
        "llm_retries_observed": trace.retries,
        "llm_errors_by_node": dict(trace.errors),
        "llm_calls_started_by_node": trace.started_calls(),
        "duplicate_metric_note": (
            "Duplicate source payload is counted from repeated serialized message/tool "
            "entries; percentage is relative to prompt characters, not tokens."
        ),
        "llm_by_node": trace.node_summary(),
        "graph_node_runs": {
            node: trace.node_invocations[node]
            for node in ("supervisor", "research_agent", "web_agent", "finalize")
        },
        "checkpointer": saver.summary(),
        "graph_error_code": error.get("code") if isinstance(error, dict) else None,
    }


async def concurrency_probe() -> dict[str, Any]:
    from langchain_core.messages import HumanMessage

    llm = create_llm()
    probe_message = [HumanMessage(content="Reply with exactly: OK")]

    async def one_call() -> dict[str, Any]:
        started = time.perf_counter()
        response = await llm.ainvoke(probe_message)
        elapsed = time.perf_counter() - started
        usage = getattr(response, "usage_metadata", None) or {}
        return {
            "seconds": round(elapsed, 4),
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
        }

    serial_started = time.perf_counter()
    serial_calls = [await one_call(), await one_call()]
    serial_seconds = time.perf_counter() - serial_started

    parallel_started = time.perf_counter()
    parallel_calls = await asyncio.gather(one_call(), one_call())
    parallel_seconds = time.perf_counter() - parallel_started
    return {
        "prompt_chars": len("Reply with exactly: OK"),
        "serial_wall_seconds": round(serial_seconds, 4),
        "serial_calls": serial_calls,
        "parallel_wall_seconds": round(parallel_seconds, 4),
        "parallel_calls": parallel_calls,
        "note": "Two-request model-only comparison; not a full graph/SEND comparison.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--prompt",
        default="キャッシュの一般的な役割を日本語で2文で説明してください。外部検索やツールは使わないでください。",
    )
    parser.add_argument("--timeout-seconds", type=int, default=600)
    parser.add_argument(
        "--include-concurrency-probe",
        action="store_true",
        help="Compare two identical short model calls run sequentially and concurrently.",
    )
    parser.add_argument(
        "--mode",
        choices=("series", "parallel"),
        default=settings.graph_execution_mode or "series",
        help="Graph execution mode (series or parallel)",
    )
    args = parser.parse_args()
    try:
        result = asyncio.run(run(args.prompt, args.timeout_seconds))
    except Exception as error:
        result = {
            "status": "failed",
            "stage": CURRENT_STAGE,
            "error_type": type(error).__name__,
            "error_message": "Details omitted; inspect the exception locally if needed.",
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1
    if args.include_concurrency_probe:
        set_stage("strata_concurrency_probe")
        try:
            result["strata_concurrency_probe"] = asyncio.run(concurrency_probe())
        except Exception as error:
            result["strata_concurrency_probe"] = {
                "status": "failed",
                "error_type": type(error).__name__,
            }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if result["status"] == "timed_out" else 0


if __name__ == "__main__":
    raise SystemExit(main())
