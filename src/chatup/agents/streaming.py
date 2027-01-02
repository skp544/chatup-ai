"""Stream the agent's output as the server-sent events the frontend reads."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph

from chatup.agents.utils import find_summary

logger = logging.getLogger(__name__)

# The most characters sent of a tool's arguments, a tool's result or a summary.
PREVIEW_LIMIT = 200

# The graph step where SummarizationMiddleware compacts the history.
COMPACTION_STEP = "SummarizationMiddleware.before_model"


def _emit(event: dict) -> str:
    """Return the event as one server-sent event: "data: {...}" and a blank line."""
    # JSON escapes newlines, so the event always fits on the one data line.
    return f"data: {json.dumps(event)}\n\n"


def iter_chat_sse_events(
    agent: CompiledStateGraph,
    message: str,
    config: RunnableConfig,
    on_complete: Callable[[], None],
) -> Iterator[str]:
    """Send a message to the agent and yield its output as server-sent events.

    Yields start, then token_start, token, tool_call and tool_result as the agent
    works, then done. on_complete runs after the agent finishes and before done.
    A failure in either ends the stream with an error event. If older messages
    were summarized along the way, a compaction event follows done.

    Read the stream to the end, or the reply won't be saved properly.
    """
    thread_id = config.get("configurable", {})["thread_id"]
    tokens: list[str] = []
    compaction: dict | None = None
    recalled: set[str] = set()
    yield _emit({"type": "start"})
    try:
        saved = agent.get_state(config).values.get("messages", [])
        # The saved messages and the new one.
        message_count = len(saved) + 1
        # PostgresSaver is synchronous, so this can't use astream().
        for part in agent.stream(
            {"messages": [HumanMessage(content=message)]},
            config,
            # "messages" gives the reply as it's written, "updates" gives each
            # finished step, with its whole tool calls and results, and "custom"
            # gives the memories added to the prompt.
            stream_mode=["messages", "updates", "custom"],
            version="v2",
        ):
            if part["type"] == "messages":
                chunk, _metadata = part["data"]
                # Tool results are streamed too, but aren't part of the reply.
                if isinstance(chunk, AIMessage) and chunk.text:
                    if not tokens:
                        yield _emit({"type": "token_start"})
                    tokens.append(str(chunk.text))
                    yield _emit({"type": "token", "content": str(chunk.text)})
            elif part["type"] == "custom":
                # The prompt is built again after a tool call, so report once.
                event = part["data"]
                if event["name"] not in recalled:
                    recalled.add(event["name"])
                    yield _emit({**event, "preview": event["preview"][:PREVIEW_LIMIT]})
            elif part["type"] == "updates":
                for step, update in part["data"].items():
                    if step != COMPACTION_STEP:
                        message_count += len((update or {}).get("messages", []))
                        yield from _tool_events(update)
                    elif update:
                        # The update lists the kept messages again, after a
                        # marker that removes the old list.
                        _remove_all, summary, *kept = update["messages"]
                        compaction = {
                            "type": "compaction",
                            "trigger": "auto",
                            "messages_before": message_count,
                            "messages_after": 1 + len(kept),
                            "summary_preview": (find_summary([summary]) or "")[
                                :PREVIEW_LIMIT
                            ],
                        }
                        message_count = compaction["messages_after"]
        on_complete()
    except Exception:
        # The 200 status is already sent, so report the failure in the stream.
        logger.exception("Streaming a reply failed for thread %s", thread_id)
        yield _emit(
            {"type": "error", "message": "Something went wrong. Please try again."}
        )
        return
    yield _emit({"type": "done", "reply": "".join(tokens), "thread_id": thread_id})
    # Sent last, because the frontend reloads the thread when it gets this.
    if compaction:
        yield _emit(compaction)


def _tool_events(update: dict | None) -> Iterator[str]:
    """Yield an event for each tool call and tool result in one step's update."""
    for message in (update or {}).get("messages", []):
        if isinstance(message, AIMessage):
            for call in message.tool_calls:
                args = ", ".join(f"{k}={v}" for k, v in call["args"].items())
                yield _emit(
                    {
                        "type": "tool_call",
                        "name": call["name"],
                        "args_summary": args[:PREVIEW_LIMIT],
                    }
                )
        elif isinstance(message, ToolMessage):
            yield _emit(
                {
                    "type": "tool_result",
                    "name": message.name or "tool",
                    "preview": str(message.text)[:PREVIEW_LIMIT],
                }
            )
