from dataclasses import dataclass
from typing import Any, cast

from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langgraph.store.base import BaseStore
from langgraph.store.postgres import PostgresStore
from psycopg import Connection
from psycopg.rows import DictRow
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from chatup.agents.background import DebouncedWorker
from chatup.agents.utils import is_summary, messages_to_openai_dicts
from chatup.config import Settings
from chatup.agents.schemas import SemanticFact, UserProfile, Episode, ProceduralBehavior

from langmem import create_memory_store_manager

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.runnables import Runnable, RunnableConfig


SEMANTIC_INSTRUCTIONS = """Record lasting facts and preferences that the user stated about themselves or their work, such as their name, age, job, location, skills, goals, pets, health, hobbies and tools. One fact per memory, written as a full sentence that makes sense on its own, such as "User is 29 years old."
Update a saved memory only when the new information is about the same thing, such as a changed job. Never overwrite it with a different fact: add a new memory instead.
Don't add a fact that is already saved. Don't record questions, the assistant's suggestions, or that something is unknown."""

PROFILE_INSTRUCTIONS = """Keep the user's profile up to date with what the user said about themselves.
Keep every saved detail unless the user corrects it, and add new ones.
Put allergies and other limits in constraints, pets and other personal details in notes, and how they want answers in preferences and communication_style.
Don't repeat list entries."""

EPISODIC_INSTRUCTIONS = """Record an episode only when the user had a problem or task, something was done about it, and the conversation shows how it turned out.
Facts about the user, preferences and one-off questions are not episodes.
If the episode is already saved, update it instead of adding another.
Otherwise record nothing."""

PROCEDURAL_INSTRUCTIONS = """You keep the rules for how an assistant should answer one user.
A rule is about HOW to answer: format, length, tone, or an approach the user asked for or confirmed worked.
Never include anything about WHO the user is, such as their name, age, job, location, skills, goals, pets, health or hobbies.
Never invent rules. Keep the saved rules unless the user changed them, and add new ones from the conversation.
Return the full updated rules, or an empty string if there are none."""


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
    # Without an index, searches ignore the query and return the newest items.
    store = PostgresStore(
        pool,
        index={
            "dims": settings.embedding_dims,
            "embed": OpenAIEmbeddings(
                model=settings.embedding_model,
                api_key=SecretStr(settings.openai_api_key),
            ),
            # Embed each item's whole value.
            "fields": ["$"],
        },
    )
    store.setup()
    return store


@dataclass
class MemoryRuntime:
    settings: Settings
    semantic: DebouncedWorker
    profile: DebouncedWorker
    episodic: DebouncedWorker
    procedural: DebouncedWorker

    def schedule_background(
        self, messages: list[BaseMessage], config: RunnableConfig
    ) -> None:
        """Update the user's memories once the thread has been quiet for a while."""
        # Tool calls and results are left out, or memories the agent just
        # searched for would be saved again. So is the compaction summary, which
        # the user didn't write.
        chat = [
            message
            for message in messages
            if isinstance(message, (HumanMessage, AIMessage))
            and message.text
            and not getattr(message, "tool_calls", None)
            and not is_summary(message)
        ]
        payload = {"messages": messages_to_openai_dicts(chat)}
        thread_id = config.get("configurable", {})["thread_id"]

        for worker in self._workers():
            worker.submit(
                thread_id, (payload, config), self.settings.memory_debounce_seconds
            )

    def shutdown(self) -> None:
        """Run any pending memory updates now and stop the worker threads."""
        workers = self._workers()
        for worker in workers:
            worker.close()
        for worker in workers:
            worker.join()

    def _workers(self) -> tuple[DebouncedWorker, ...]:
        return (self.semantic, self.profile, self.episodic, self.procedural)


def _worker(name: str, manager: Runnable) -> DebouncedWorker:
    """Return a worker that runs the memory manager on each (payload, config) job."""
    return DebouncedWorker(
        f"{name} memory", lambda job: manager.invoke(job[0], config=job[1])
    )


def _remove_duplicate_facts(store: BaseStore, user_id: str) -> None:
    """Delete facts saved more than once, keeping the oldest copy.

    The memory model sometimes saves a fact again despite seeing it.
    """
    namespace = ("users", user_id, "semantic")
    seen: set[str] = set()
    items = store.search(namespace, limit=1000)
    for item in sorted(items, key=lambda item: item.created_at):
        fact = " ".join(item.value["content"]["fact"].lower().split()).rstrip(".")
        if fact in seen:
            store.delete(namespace, item.key)
        seen.add(fact)


def _update_rules(
    model: ChatOpenAI, store: BaseStore, payload: dict, config: RunnableConfig
) -> None:
    """Rewrite the user's response rules from the conversation.

    This doesn't use langmem's manager, whose own prompt asks the model to
    remember everything, so facts about the user ended up in the rules.
    """
    user_id = config.get("configurable", {})["langgraph_user_id"]
    namespace = ("users", user_id, "procedural")
    saved = store.get(namespace, "default")
    current = saved.value["content"]["rules"] if saved else ""
    conversation = "\n".join(
        f"{message['role']}: {message['content']}" for message in payload["messages"]
    )

    result = cast(
        ProceduralBehavior,
        model.with_structured_output(ProceduralBehavior).invoke(
            [
                ("system", PROCEDURAL_INSTRUCTIONS),
                (
                    "human",
                    f"Saved rules:\n{current or '(none)'}\n\nConversation:\n{conversation}",
                ),
            ]
        ),
    )

    rules = result.rules.strip()
    if rules and rules != current:
        value = {"kind": "ProceduralBehavior", "content": {"rules": rules}}
        store.put(namespace, "default", value)


def build_memory_runtime(settings: Settings, store: PostgresStore) -> MemoryRuntime:
    model = ChatOpenAI(
        model=settings.memory_model, api_key=SecretStr(settings.openai_api_key)
    )

    semantic_manager = create_memory_store_manager(
        model,
        namespace=("users", "{langgraph_user_id}", "semantic"),
        schemas=[SemanticFact],
        instructions=SEMANTIC_INSTRUCTIONS,
        # How many saved memories it sees. Too few leads to duplicates.
        query_limit=20,
        store=store,
    )

    profile_manager = create_memory_store_manager(
        model,
        namespace=("users", "{langgraph_user_id}", "profile"),
        schemas=[UserProfile],
        # One profile per user, updated in place. With inserts off, the empty
        # default is what gives a new user a profile to update.
        default={},
        enable_inserts=False,
        instructions=PROFILE_INSTRUCTIONS,
        store=store,
    )

    episodic_manager = create_memory_store_manager(
        model,
        namespace=("users", "{langgraph_user_id}", "episodic"),
        schemas=[Episode],
        instructions=EPISODIC_INSTRUCTIONS,
        query_limit=10,
        store=store,
    )

    def update_semantic(job: tuple[Any, RunnableConfig]) -> None:
        payload, config = job
        semantic_manager.invoke(payload, config=config)
        user_id = config.get("configurable", {})["langgraph_user_id"]
        _remove_duplicate_facts(store, user_id)

    return MemoryRuntime(
        settings=settings,
        semantic=DebouncedWorker("semantic memory", update_semantic),
        profile=_worker("profile", profile_manager),
        episodic=_worker("episodic", episodic_manager),
        procedural=DebouncedWorker(
            "procedural memory", lambda job: _update_rules(model, store, *job)
        ),
    )
