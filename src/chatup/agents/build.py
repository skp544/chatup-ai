"""Agent construction."""

from __future__ import annotations

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph.state import CompiledStateGraph
from pydantic import SecretStr

from chatup.config.settings import Settings

RECURSION_LIMIT = 50


def build_agent(settings: Settings, checkpointer: PostgresSaver) -> CompiledStateGraph:
    """Build a ReAct agent that saves its conversation state to Postgres."""
    model = ChatOpenAI(
        model=settings.chat_model, api_key=SecretStr(settings.openai_api_key)
    )
    agent = create_agent(model=model, tools=[], checkpointer=checkpointer)
    return agent.with_config({"recursion_limit": RECURSION_LIMIT})
