"""Memory business logic."""

from __future__ import annotations

from chatup.agents.runtime import AppRuntime


def list_all_memories(runtime: AppRuntime, user_id: str) -> dict[str, list[dict]]:
    """Return the user's saved memories as plain dicts, grouped by kind.

    The kinds are semantic, episodes, procedural and profile.
    """
    return {
        kind: [item.dict() for item in items]
        for kind, items in runtime.list_memories(user_id).items()
    }


def list_memory_by_type(
    runtime: AppRuntime, user_id: str, memory_type: str
) -> list[dict]:
    """Return the user's saved memories of one kind as plain dicts.

    Raises ValueError if the kind is not one list_all_memories() returns.
    """
    memories = list_all_memories(runtime, user_id)
    if memory_type not in memories:
        raise ValueError(f"Unknown memory type: {memory_type}")
    return memories[memory_type]
