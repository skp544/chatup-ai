"""Shared objects the app needs to run the agent."""

from __future__ import annotations

from collections.abc import Iterator, Sequence

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.store.base import SearchItem
from langgraph.store.postgres import PostgresStore
from psycopg import Connection
from psycopg.rows import DictRow
from psycopg_pool import ConnectionPool

from chatup.agents.build import build_agent
from chatup.agents.memory_runtime import (
    MemoryRuntime,
    build_memory_runtime,
    build_store,
)
from chatup.agents.utils import to_chat_history
from chatup.config.settings import Settings
from chatup.schemas.api import MessageItem


MEMORY_LIMIT = 50

# Result key -> last part of the store namespace.
MEMORY_NAMESPACES = {
    "semantic": "semantic",
    "episodes": "episodic",
    "procedural": "procedural",
    "profile": "profile",
}


def last_assistant_reply(messages: Sequence[BaseMessage]) -> str:
    """Return the text of the most recent assistant message."""
    for message in reversed(messages):
        if isinstance(message, AIMessage):
            return str(message.text)
    raise ValueError("No assistant message found")


class AppRuntime:
    def __init__(
        self,
        settings: Settings,
        checkpointer: PostgresSaver,
        agent: CompiledStateGraph,
        store: PostgresStore,
        memory_runtime: MemoryRuntime,
    ) -> None:
        self.settings = settings
        self.checkpointer = checkpointer
        self.agent = agent
        self.store = store
        self.memory_runtime = memory_runtime

    @classmethod
    def create_app_runtime(cls, settings: Settings) -> AppRuntime:
        """Build a runtime with its own checkpointer, store, agent and memory runtime.

        Creates the checkpoint and store tables if needed. Call close() when done.
        """
        store = build_store(settings)
        pool: ConnectionPool[Connection[DictRow]] = ConnectionPool(
            conninfo=settings.psycopg_url,
            connection_class=Connection[DictRow],
            # PostgresSaver needs autocommit and dict rows.
            kwargs={
                "autocommit": True,
                "prepare_threshold": 0,
                "row_factory": settings.postgres_row_factory,
            },
            min_size=settings.postgres_pool_min_size,
            max_size=settings.postgres_pool_max_size,
            open=True,
        )
        checkpointer = PostgresSaver(pool)
        checkpointer.setup()
        agent = build_agent(settings, checkpointer, store)
        memory_runtime = build_memory_runtime(settings, store)
        return cls(settings, checkpointer, agent, store, memory_runtime)

    def close(self) -> None:
        """Stop background memory work and close the database connections."""
        # Pending memory updates write to the store, so finish them first.
        self.memory_runtime.shutdown()
        if isinstance(self.checkpointer.conn, ConnectionPool):
            self.checkpointer.conn.close()
        if isinstance(self.store.conn, ConnectionPool):
            self.store.conn.close()

    def chat(self, user_id: str, thread_id: str, message: str) -> str:
        """Send a message to the agent and return its reply.

        Saved history is looked up by thread ID alone, so the caller must first
        check that the thread belongs to the user.
        """
        result = self.agent.invoke(
            {"messages": [HumanMessage(content=message)]},
            self._thread_config(user_id, thread_id),
        )
        reply = last_assistant_reply(result["messages"])
        self.memory_runtime.schedule_background(
            result["messages"], self._thread_config(user_id, thread_id)
        )
        return reply

    def stream_chat(self, user_id: str, thread_id: str, message: str) -> Iterator[str]:
        """Send a message to the agent and yield its reply as the model writes it.

        Read the stream to the end, or the reply won't be saved properly. As with
        chat(), the caller must first check that the thread belongs to the user.
        """
        # PostgresSaver is synchronous, so this can't use astream().
        for part in self.agent.stream(
            {"messages": [HumanMessage(content=message)]},
            self._thread_config(user_id, thread_id),
            stream_mode="messages",
            version="v2",
        ):
            chunk, _metadata = part["data"]
            # Tool results are streamed too, but aren't part of the reply.
            if isinstance(chunk, AIMessage) and chunk.text:
                yield str(chunk.text)

        config = self._thread_config(user_id, thread_id)
        messages = self.agent.get_state(config).values["messages"]
        self.memory_runtime.schedule_background(messages, config)

    def get_chat_history(self, user_id: str, thread_id: str) -> list[MessageItem]:
        """Return the thread's saved user and assistant messages, oldest first.

        Returns an empty list if nothing is saved. As with chat(), the caller must
        first check that the thread belongs to the user.
        """
        snapshot = self.agent.get_state(self._thread_config(user_id, thread_id))
        return to_chat_history(snapshot.values.get("messages", []))

    def delete_chat_history(self, thread_id: str) -> None:
        """Delete everything the checkpointer saved for the thread.

        Does not check ownership, so the caller must already have done that.
        """
        self.checkpointer.delete_thread(thread_id)

    def list_memories(self, user_id: str) -> dict[str, list[SearchItem]]:
        """Return the user's saved memories, grouped by kind.

        Each kind holds at most MEMORY_LIMIT items.
        """
        return {
            kind: self.store.search(("users", user_id, name), limit=MEMORY_LIMIT)
            for kind, name in MEMORY_NAMESPACES.items()
        }

    @staticmethod
    def _thread_config(user_id: str, thread_id: str) -> RunnableConfig:
        return {
            "configurable": {
                "thread_id": thread_id,
                "langgraph_user_id": user_id,
                "user_id": user_id,
            }
        }
