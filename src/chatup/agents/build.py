"""Agent construction."""

from __future__ import annotations

import json
from typing import cast

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.config import get_config
from langgraph.graph.state import CompiledStateGraph
from langgraph.store.base import BaseStore, SearchItem, SearchOp
from langgraph.store.postgres import PostgresStore
from pydantic import SecretStr

from langmem import create_search_memory_tool

from chatup.config.settings import Settings

RECURSION_LIMIT = 50

FACT_LIMIT = 5
EPISODE_LIMIT = 3

SYSTEM_PROMPT = """You are a helpful assistant with a long-term memory of the user.
Saved memories that match the latest message are listed below. Some may not be relevant: only bring up the ones that are.
If a question about the user isn't answered by them, search your memory and ask for at least 5 results.
Follow the user's saved response rules and preferences."""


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


@dynamic_prompt
def memory_prompt(request: ModelRequest) -> str:
    """Add the user's saved memories to the system prompt.

    The profile and response rules are always added. Facts and episodes are added
    if they match the user's latest message.
    """
    user_id = get_config().get("configurable", {})["langgraph_user_id"]
    store = request.runtime.store
    assert store is not None, "the agent is built with a store"
    sections = [SYSTEM_PROMPT]

    for title, kind in (("User profile", "profile"), ("Response rules", "procedural")):
        for item in store.search(("users", user_id, kind), limit=1):
            # Leave out the fields that are still empty.
            content = {k: v for k, v in item.value["content"].items() if v}
            if content:
                sections.append(f"{title}: {json.dumps(content, ensure_ascii=False)}")

    query = next(
        (
            str(message.text)
            for message in reversed(request.messages)
            if isinstance(message, HumanMessage)
        ),
        "",
    )
    if query.strip():
        facts, episodes = _matching_memories(store, user_id, query)
        if facts:
            lines = [f"- {item.value['content']['fact']}" for item in facts]
            sections.append("\n".join(["Facts about the user:", *lines]))
        if episodes:
            lines = [
                "- {observation} Result: {result}".format(**item.value["content"])
                for item in episodes
            ]
            sections.append("\n".join(["Past episodes:", *lines]))

    return "\n\n".join(sections)


def build_agent(
    settings: Settings, checkpointer: PostgresSaver, store: PostgresStore
) -> CompiledStateGraph:
    """Build a ReAct agent that saves its conversation state to Postgres."""
    model = ChatOpenAI(
        model=settings.chat_model, api_key=SecretStr(settings.openai_api_key)
    )
    agent = create_agent(
        model=model,
        tools=[
            # Read-only: background extraction does all the writing. langmem's
            # memory tool saves a different format, which makes extraction fail.
            create_search_memory_tool(("users", "{langgraph_user_id}", "semantic")),
        ],
        middleware=[memory_prompt],
        checkpointer=checkpointer,
        store=store,
    )
    return agent.with_config({"recursion_limit": RECURSION_LIMIT})
