"""Helpers for working with agent messages."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any, cast

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    ToolMessage,
    convert_to_openai_messages,
)

from chatup.schemas.api import ActivityItem, MessageItem

# The most characters sent of a tool's arguments, a tool's result or a summary.
PREVIEW_LIMIT = 200

# Where a reply notes which memories were in its prompt.
RECALLED_KEY = "recalled_memories"

# How SummarizationMiddleware starts the summary message it writes.
SUMMARY_PREFIX = "Here is a summary of the conversation to date:\n\n"


def is_summary(message: BaseMessage) -> bool:
    """Return True for the summary that compaction puts in place of older messages.

    It's a HumanMessage, but the user didn't write it.
    """
    return message.additional_kwargs.get("lc_source") == "summarization"


def find_summary(messages: Sequence[BaseMessage]) -> str | None:
    """Return the text of the compaction summary, or None if there isn't one."""
    for message in messages:
        if is_summary(message):
            return str(message.text).removeprefix(SUMMARY_PREFIX)
    return None


def tool_events(message: BaseMessage) -> Iterator[dict[str, str]]:
    """Yield a stream event for each tool call or tool result in the message."""
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            args = ", ".join(f"{k}={v}" for k, v in call["args"].items())
            yield {
                "type": "tool_call",
                "name": call["name"],
                "args_summary": args[:PREVIEW_LIMIT],
            }
    elif isinstance(message, ToolMessage):
        yield {
            "type": "tool_result",
            "name": message.name or "tool",
            "preview": str(message.text)[:PREVIEW_LIMIT],
        }


def _activity_item(event: dict[str, str], item_id: str) -> ActivityItem:
    detail = event.get("args_summary", event.get("preview", ""))
    return ActivityItem(
        id=item_id, kind=event["type"], name=event["name"], detail=detail
    )


def to_chat_history(messages: Sequence[BaseMessage]) -> list[MessageItem]:
    """Return the user and assistant messages that have text, oldest first.

    Leaves out system and tool messages, assistant messages that only call tools,
    and the compaction summary. The tool calls, tool results and memories used in
    a turn are listed as the activity of its reply.
    """
    history: list[MessageItem] = []
    # The steps seen since the last message that was added.
    events: list[dict[str, str]] = []
    # The memories are noted again after a tool call, so list each one once.
    recalled: set[str] = set()
    for message in messages:
        if is_summary(message):
            continue
        text = str(message.text)
        if isinstance(message, HumanMessage):
            events, recalled = [], set()
            if text.strip():
                history.append(MessageItem(role="user", content=text))
        elif isinstance(message, AIMessage):
            for memory in message.additional_kwargs.get(RECALLED_KEY, []):
                if memory["name"] not in recalled:
                    recalled.add(memory["name"])
                    events.append({"type": "tool_result", **memory})
            if text.strip():
                activity = [
                    _activity_item(event, f"{message.id}-{index}")
                    for index, event in enumerate(events)
                ]
                history.append(
                    MessageItem(role="assistant", content=text, activity=activity)
                )
                events = []
        events.extend(tool_events(message))
    return history


def messages_to_openai_dicts(messages: Sequence[BaseMessage]) -> list[dict[str, Any]]:
    """Return the messages as OpenAI chat-format dicts, in the same order.

    Roles are system, user, assistant and tool. Assistant tool calls and the
    matching tool_call_id on tool messages are kept.
    """
    # A list input always gives a list back; the declared return type is wider.
    return cast(list[dict[str, Any]], convert_to_openai_messages(list(messages)))
