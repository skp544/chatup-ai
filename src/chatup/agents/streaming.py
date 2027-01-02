"""Stream the agent's output as the server-sent events the frontend reads."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph

logger = logging.getLogger(__name__)

# The most characters sent of a tool's arguments or result.
PREVIEW_LIMIT = 200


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
    A failure in either ends the stream with an error event.

    Read the stream to the end, or the reply won't be saved properly.
    """
    thread_id = config.get("configurable", {})["thread_id"]
    tokens: list[str] = []
    yield _emit({"type": "start"})
    try:
        # PostgresSaver is synchronous, so this can't use astream().
        for part in agent.stream(
            {"messages": [HumanMessage(content=message)]},
            config,
            # "messages" gives the reply as it's written, "updates" gives each
            # finished step, with its whole tool calls and results.
            stream_mode=["messages", "updates"],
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
            elif part["type"] == "updates":
                for update in part["data"].values():
                    yield from _tool_events(update)
        on_complete()
    except Exception:
        # The 200 status is already sent, so report the failure in the stream.
        logger.exception("Streaming a reply failed for thread %s", thread_id)
        yield _emit(
            {"type": "error", "message": "Something went wrong. Please try again."}
        )
        return
    yield _emit({"type": "done", "reply": "".join(tokens), "thread_id": thread_id})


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
