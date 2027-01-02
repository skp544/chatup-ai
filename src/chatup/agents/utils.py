"""Helpers for working with agent messages."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    convert_to_openai_messages,
)

from chatup.schemas.api import MessageItem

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


def to_chat_history(messages: Sequence[BaseMessage]) -> list[MessageItem]:
    """Return the user and assistant messages that have text, oldest first.

    Leaves out system and tool messages, assistant messages that only call tools,
    and the compaction summary.
    """
    history: list[MessageItem] = []
    for message in messages:
        text = str(message.text)
        if not text.strip() or is_summary(message):
            continue
        if isinstance(message, HumanMessage):
            history.append(MessageItem(role="user", content=text))
        elif isinstance(message, AIMessage):
            history.append(MessageItem(role="assistant", content=text))
    return history


def messages_to_openai_dicts(messages: Sequence[BaseMessage]) -> list[dict[str, Any]]:
    """Return the messages as OpenAI chat-format dicts, in the same order.

    Roles are system, user, assistant and tool. Assistant tool calls and the
    matching tool_call_id on tool messages are kept.
    """
    # A list input always gives a list back; the declared return type is wider.
    return cast(list[dict[str, Any]], convert_to_openai_messages(list(messages)))
