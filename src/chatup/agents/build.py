"""Agent construction."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import cast

from langchain.agents import create_agent
from langchain.agents.middleware import (
    ModelRequest,
    ModelResponse,
    SummarizationMiddleware,
    wrap_model_call,
)
from langchain.agents.middleware.summarization import ContextSize
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.config import get_config
from langgraph.graph.state import CompiledStateGraph
from langgraph.store.base import BaseStore, SearchItem, SearchOp
from langgraph.store.postgres import PostgresStore
from pydantic import SecretStr

from langmem import create_search_memory_tool

from chatup.agents.utils import PREVIEW_LIMIT, RECALLED_KEY, is_summary
from chatup.config.settings import Settings

RECURSION_LIMIT = 50

FACT_LIMIT = 5
EPISODE_LIMIT = 3

SYSTEM_PROMPT = """You are a helpful assistant with a long-term memory of the user.
Saved memories that match the latest message are listed below. Some may not be relevant: only bring up the ones that are.
If a question about the user isn't answered by them, search your memory and ask for at least 5 results.
Follow the user's saved response rules and preferences."""

SUMMARY_PROMPT = """Summarize the conversation below between a user and an assistant. The summary replaces these messages, so the assistant only knows what you write.

Keep what the user wants, what they said about themselves, the answers and decisions already given, and anything still open. Carry over the details of any earlier summary. Write concise Markdown and nothing else.

<messages>
{messages}
</messages>"""


def _matching_memories(
    store: BaseStore, user_id: str, query: str
) -> tuple[list[SearchItem], list[SearchItem]]:
    """Return the saved facts and episodes that best match the query."""
    # One batch, so the query is embedded once.
    facts, episodes = store.batch(
        [
            SearchOp(("users", user_id, "semantic"), query=query, limit=FACT_LIMIT),
            SearchOp(("users", user_id, "episodic"), query=query, limit=EPISODE_LIMIT),
        ]
    )
    return cast(list[SearchItem], facts), cast(list[SearchItem], episodes)


def _report_memory(
    request: ModelRequest, recalled: list[dict], kind: str, lines: list[str]
) -> None:
    """Note that memories of this kind went into the prompt.

    They aren't tool calls, but are sent as tool results so the activity panel
    shows them. Nothing is sent when the agent isn't being streamed.
    """
    memory = {"name": f"{kind}_memory", "preview": "; ".join(lines)[:PREVIEW_LIMIT]}
    recalled.append(memory)
    request.runtime.stream_writer({"type": "tool_result", **memory})


def _prompt_with_memories(request: ModelRequest) -> tuple[str, list[dict]]:
    """Return the system prompt and the memories that were added to it.

    The profile and response rules are always added. Facts and episodes are added
    if they match the user's latest message.
    """
    user_id = get_config().get("configurable", {})["langgraph_user_id"]
    store = request.runtime.store
    assert store is not None, "the agent is built with a store"
    sections = [SYSTEM_PROMPT]
    recalled: list[dict] = []

    for title, kind in (("User profile", "profile"), ("Response rules", "procedural")):
        for item in store.search(("users", user_id, kind), limit=1):
            # Leave out the fields that are still empty.
            content = {k: v for k, v in item.value["content"].items() if v}
            if content:
                sections.append(f"{title}: {json.dumps(content, ensure_ascii=False)}")
                lines = [f"{k}: {v}" for k, v in content.items()]
                _report_memory(request, recalled, kind, lines)

    query = next(
        (
            str(message.text)
            for message in reversed(request.messages)
            if isinstance(message, HumanMessage) and not is_summary(message)
        ),
        "",
    )
    if query.strip():
        facts, episodes = _matching_memories(store, user_id, query)
        if facts:
            lines = [f"- {item.value['content']['fact']}" for item in facts]
            sections.append("\n".join(["Facts about the user:", *lines]))
            found = [item.value["content"]["fact"] for item in facts]
            _report_memory(request, recalled, "semantic", found)
        if episodes:
            lines = [
                "- {observation} Result: {result}".format(**item.value["content"])
                for item in episodes
            ]
            sections.append("\n".join(["Past episodes:", *lines]))
            found = [item.value["content"]["observation"] for item in episodes]
            _report_memory(request, recalled, "episodic", found)

    return "\n\n".join(sections), recalled


@wrap_model_call
def memory_prompt(
    request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]
) -> ModelResponse:
    """Give the model the memory prompt, and note on its reply what was in it."""
    prompt, recalled = _prompt_with_memories(request)
    response = handler(request.override(system_message=SystemMessage(content=prompt)))
    if recalled:
        # Saved with the reply, so the activity is still there after a reload.
        response.result[0].additional_kwargs[RECALLED_KEY] = recalled
    return response


def build_chat_model(settings: Settings) -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.chat_model, api_key=SecretStr(settings.openai_api_key)
    )


def build_summarizer(
    model: ChatOpenAI, settings: Settings, trigger: ContextSize
) -> SummarizationMiddleware:
    """Build the middleware that replaces older messages with a summary."""
    return SummarizationMiddleware(
        model=model,
        trigger=trigger,
        keep=("messages", settings.compaction_keep_messages),
        summary_prompt=SUMMARY_PROMPT,
        # The default drops all but the last 4000 tokens before summarizing,
        # which would lose the earlier summary.
        trim_tokens_to_summarize=None,
    )


def build_agent(
    settings: Settings, checkpointer: PostgresSaver, store: PostgresStore
) -> CompiledStateGraph:
    """Build a ReAct agent that saves its conversation state to Postgres."""
    model = build_chat_model(settings)
    agent = create_agent(
        model=model,
        tools=[
            # Read-only: background extraction does all the writing. langmem's
            # memory tool saves a different format, which makes extraction fail.
            create_search_memory_tool(("users", "{langgraph_user_id}", "semantic")),
        ],
        middleware=[
            build_summarizer(
                model, settings, ("tokens", settings.compaction_trigger_tokens)
            ),
            memory_prompt,
        ],
        checkpointer=checkpointer,
        store=store,
    )
    return agent.with_config({"recursion_limit": RECURSION_LIMIT})
