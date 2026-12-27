"""Agent construction."""

from __future__ import annotations

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.store.postgres import PostgresStore
from pydantic import SecretStr

from langmem import create_manage_memory_tool, create_search_memory_tool


from chatup.config.settings import Settings

RECURSION_LIMIT = 50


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
            create_manage_memory_tool(("users", "{langgraph_user_id}", "semantic")),
            create_search_memory_tool(("users", "{langgraph_user_id}", "semantic")),
        ],
        checkpointer=checkpointer,
        store=store,
    )
    return agent.with_config({"recursion_limit": RECURSION_LIMIT})
