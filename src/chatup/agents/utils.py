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


def to_chat_history(messages: Sequence[BaseMessage]) -> list[MessageItem]:
    """Return the user and assistant messages that have text, oldest first.

    Leaves out system and tool messages, and assistant messages that only call tools.
    """
    history: list[MessageItem] = []
    for message in messages:
        text = str(message.text)
        if not text.strip():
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
