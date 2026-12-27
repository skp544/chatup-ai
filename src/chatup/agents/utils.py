"""Helpers for working with agent messages."""

from __future__ import annotations

from collections.abc import Sequence

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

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
