"""Chat logic with a self-managed, in-memory short-term memory."""

from __future__ import annotations

from functools import lru_cache

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from chatup.agents.runtime import AppRuntime
from chatup.config.settings import get_settings
from chatup.repositories import get_thread, touch_thread
from chatup.schemas.api import ChatResponse

SYSTEM_PROMPT = "You are ChatUp, a helpful assistant."

# Messages per (user_id, thread_id). Lost on restart and not shared between processes.
_mem: dict[tuple[str, str], list[BaseMessage]] = {}


class ThreadNotFoundError(Exception):
    """Raised when the user has no thread with the given ID."""


@lru_cache
def _get_llm() -> ChatOpenAI:
    settings = get_settings()
    return ChatOpenAI(
        model=settings.chat_model, api_key=SecretStr(settings.openai_api_key)
    )


def chat_once(
    pool: ConnectionPool, user_id: str, thread_id: str, message: str
) -> ChatResponse:
    """Send one message in the user's thread and return the assistant's reply.

    Raises ThreadNotFoundError if the thread does not belong to the user.
    """
    if get_thread(pool, user_id, thread_id) is None:
        raise ThreadNotFoundError(thread_id)

    key = (user_id, thread_id)

    history = _mem.setdefault(key, [SystemMessage(content=SYSTEM_PROMPT)])
    user_message = HumanMessage(content=message)
    content = _get_llm().invoke([*history, user_message]).content
    text = content if isinstance(content, str) else str(content)

    # Saved only after a reply, so a failed call leaves no unanswered message.
    history.extend([user_message, AIMessage(content=text)])
    touch_thread(pool, thread_id)
    return ChatResponse(thread_id=thread_id, text=text)


def chat_with_agent(
    pool: ConnectionPool,
    runtime: AppRuntime,
    user_id: str,
    thread_id: str,
    message: str,
) -> ChatResponse:
    """Send one message to the agent, whose history is saved in Postgres.

    Raises ThreadNotFoundError if the thread does not belong to the user.
    """
    if get_thread(pool, user_id, thread_id) is None:
        raise ThreadNotFoundError(thread_id)

    text = runtime.chat(user_id, thread_id, message)
    touch_thread(pool, thread_id)
    return ChatResponse(thread_id=thread_id, text=text)
