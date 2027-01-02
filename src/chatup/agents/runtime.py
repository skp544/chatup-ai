"""Shared objects the app needs to run the agent."""

from __future__ import annotations

from collections.abc import Sequence

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.store.base import SearchItem
from langgraph.store.postgres import PostgresStore
from psycopg import Connection
from psycopg.rows import DictRow
from psycopg_pool import ConnectionPool

from chatup.agents.build import build_agent, build_chat_model, build_summarizer
from chatup.agents.memory_runtime import (
    MemoryRuntime,
    build_memory_runtime,
    build_store,
)
from chatup.agents.utils import find_summary, to_chat_history
from chatup.config.settings import Settings
from chatup.schemas.api import CompactThreadResponse, MessageItem


MEMORY_LIMIT = 50
SUMMARY_PREVIEW_LIMIT = 200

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
            self.thread_config(user_id, thread_id),
        )
        reply = last_assistant_reply(result["messages"])
        self.memory_runtime.schedule_background(
            result["messages"], self.thread_config(user_id, thread_id)
        )
        return reply

    def get_chat_history(self, user_id: str, thread_id: str) -> list[MessageItem]:
        """Return the thread's saved user and assistant messages, oldest first.

        Returns an empty list if nothing is saved. As with chat(), the caller must
        first check that the thread belongs to the user.
        """
        snapshot = self.agent.get_state(self.thread_config(user_id, thread_id))
        return to_chat_history(snapshot.values.get("messages", []))

    def get_compaction_summary(self, user_id: str, thread_id: str) -> str | None:
        """Return the summary of the thread's compacted messages, if any.

        As with chat(), the caller must first check that the thread belongs to
        the user.
        """
        snapshot = self.agent.get_state(self.thread_config(user_id, thread_id))
        return find_summary(snapshot.values.get("messages", []))

    def compact_thread(self, user_id: str, thread_id: str) -> CompactThreadResponse:
        """Summarize the thread's older messages now, however short it is.

        The newest messages are kept, as in automatic compaction. As with chat(),
        the caller must first check that the thread belongs to the user.
        """
        config = self.thread_config(user_id, thread_id)
        snapshot = self.agent.get_state(config)
        messages = snapshot.values.get("messages", [])
        keep = self.settings.compaction_keep_messages

        def unchanged(detail: str) -> CompactThreadResponse:
            return CompactThreadResponse(
                thread_id=thread_id,
                compacted=False,
                messages_before=len(messages),
                messages_after=len(messages),
                detail=detail,
            )

        # Putting a summary in place of one message wouldn't shorten anything.
        if len(messages) <= keep + 1:
            return unchanged(
                f"Nothing to compact yet. The newest {keep} messages are always kept."
            )

        summarizer = build_summarizer(
            build_chat_model(self.settings), self.settings, ("messages", 1)
        )
        # The middleware doesn't use the runtime, so an empty one will do.
        update = summarizer.before_model({"messages": list(messages)}, Runtime())
        if update is None:
            return unchanged("Nothing to compact yet.")

        # Writing the update replaces the whole list, so it would erase anything
        # sent while the summary was being written.
        if self.agent.get_state(config).config != snapshot.config:
            return unchanged("The thread changed while compacting. Please try again.")
        # Written as the model's step, so the graph has nothing left to run.
        self.agent.update_state(config, update, as_node="model")

        _remove_all, summary_message, *kept = update["messages"]
        summary = find_summary([summary_message]) or ""
        return CompactThreadResponse(
            thread_id=thread_id,
            compacted=True,
            messages_before=len(messages),
            messages_after=1 + len(kept),
            summary_preview=summary[:SUMMARY_PREVIEW_LIMIT],
            summary=summary,
            detail="Older messages were summarized.",
        )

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
    def thread_config(user_id: str, thread_id: str) -> RunnableConfig:
        return {
            "configurable": {
                "thread_id": thread_id,
                "langgraph_user_id": user_id,
                "user_id": user_id,
            }
        }
