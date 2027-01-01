from dataclasses import dataclass

from langchain_openai import ChatOpenAI
from langgraph.store.postgres import PostgresStore
from psycopg import Connection
from psycopg.rows import DictRow
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from chatup.agents.utils import messages_to_openai_dicts
from chatup.config import Settings
from chatup.agents.schemas import SemanticFact, UserProfile, Episode, ProceduralBehavior

from langmem import ReflectionExecutor, create_memory_store_manager
from langmem.reflection import LocalReflectionExecutor

from langchain_core.messages import BaseMessage
from langchain_core.runnables import RunnableConfig


def build_store(settings: Settings) -> PostgresStore:
    """Build a memory store with its own connection pool.

    Creates the store tables if needed. Call store.conn.close() when done.
    """
    pool: ConnectionPool[Connection[DictRow]] = ConnectionPool(
        conninfo=settings.psycopg_url,
        connection_class=Connection[DictRow],
        # PostgresStore needs autocommit and dict rows.
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": settings.postgres_row_factory,
        },
        min_size=settings.postgres_pool_min_size,
        max_size=settings.postgres_pool_max_size,
        open=True,
    )
    store = PostgresStore(pool)
    store.setup()
    return store


@dataclass
class MemoryRuntime:
    settings: Settings
    semantic: LocalReflectionExecutor
    profile: LocalReflectionExecutor
    episodic: LocalReflectionExecutor
    procedural: LocalReflectionExecutor

    def schedule_background(
        self, messages: list[BaseMessage], config: RunnableConfig
    ) -> None:

        payload = {"messages": messages_to_openai_dicts(messages)}
        delay = int(self.settings.memory_debounce_seconds)

        for executor in (self.semantic, self.profile, self.episodic, self.procedural):
            executor.submit(payload, config=config, after_seconds=delay)

    def shutdown(self) -> None:
        """Run any pending memory updates now and stop the worker threads."""
        executors = (self.semantic, self.profile, self.episodic, self.procedural)
        # Don't use shutdown(wait=True): if a newer message replaced a pending
        # update, langmem's worker crashes while draining and the wait never ends.
        for executor in executors:
            executor.shutdown(wait=False)
        for executor in executors:
            executor._worker.join()


def build_memory_runtime(settings: Settings, store: PostgresStore) -> MemoryRuntime:
    model = ChatOpenAI(
        model=settings.memory_model, api_key=SecretStr(settings.openai_api_key)
    )

    semantic_manager = create_memory_store_manager(
        model,
        namespace=("users", "{langgraph_user_id}", "semantic"),
        schemas=[SemanticFact],
        instructions="Extract durable facts and preferences from the conversation. Focus on what is important to remember for the assistant to use in the future.",
        store=store,
    )

    profile_manager = create_memory_store_manager(
        model,
        namespace=("users", "{langgraph_user_id}", "profile"),
        schemas=[UserProfile],
        instructions="Extract user profile information from the conversation. Focus on what is important to remember for the assistant to use in the future.",
        store=store,
    )

    episodic_manager = create_memory_store_manager(
        model,
        namespace=("users", "{langgraph_user_id}", "episodic"),
        schemas=[Episode],
        instructions="Capture and reflect on key episodes or situations that shaped the user's needs or interactions. Focus on what is important to remember for the assistant to use in the future.",
        store=store,
    )
    procedural_manager = create_memory_store_manager(
        model,
        namespace=("users", "{langgraph_user_id}", "procedural"),
        schemas=[ProceduralBehavior],
        instructions="Capture and reflect on key procedural behaviors or patterns that the user has exhibited. Focus on what is important to remember for the assistant to use in the future.",
        store=store,
    )

    return MemoryRuntime(
        settings=settings,
        semantic=ReflectionExecutor(semantic_manager, store=store),
        profile=ReflectionExecutor(profile_manager, store=store),
        episodic=ReflectionExecutor(episodic_manager, store=store),
        procedural=ReflectionExecutor(procedural_manager, store=store),
    )
