"""Agent construction."""

from __future__ import annotations

import json

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, dynamic_prompt
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.config import get_config
from langgraph.graph.state import CompiledStateGraph
from langgraph.store.postgres import PostgresStore
from pydantic import SecretStr

from langmem import create_search_memory_tool

from chatup.config.settings import Settings

RECURSION_LIMIT = 50

SYSTEM_PROMPT = """You are a helpful assistant with a long-term memory of the user.
Before answering a question about the user, search your memory and ask for at least 5 results.
Follow the user's saved response rules and preferences."""


@dynamic_prompt
def memory_prompt(request: ModelRequest) -> str:
    """Add the user's saved profile and response rules to the system prompt."""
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
