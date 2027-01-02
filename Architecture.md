# ChatUp architecture

ChatUp is a chat app whose agent remembers two things: the current conversation (**short-term memory**) and what it has learned about the user across conversations (**long-term memory**). Long conversations are **summarized** so they don't grow without limit.

## Overview

```mermaid
flowchart LR
    UI["React + Vite frontend"] -->|"HTTP and server-sent events"| API["FastAPI routers"]
    API --> SVC["Services"]
    SVC --> REPO["Repositories"]
    SVC --> RT["AppRuntime"]
    RT --> AGENT["LangGraph agentV"]
    RT --> BG["Background memory workers"]
    REPO --> T[("Users and threads")]
    AGENT --> CP[("Checkpoints: short-term")]
    AGENT --> ST[("Store: long-term")]
    BG --> ST
    AGENT --> LLM["OpenAI"]
    BG --> LLM
```

All three kinds of data live in one Postgres database (with pgvector).

| Layer | Location | Responsibility |
|---|---|---|
| Frontend | `frontend/src/` | Chat UI, thread list, memory panel |
| Routers | `src/chatup/api/routers/` | HTTP endpoints and status codes |
| Services | `src/chatup/services/` | Ownership checks and use cases |
| Agent | `src/chatup/agents/` | Agent, memory, summarization, streaming |
| Repositories | `src/chatup/repositories/` | SQL for users and threads |
| Settings | `src/chatup/config/settings.py` | Values read from `.env` |

`AppRuntime` ([runtime.py](src/chatup/agents/runtime.py)) is created once when the app starts. It holds the agent, the checkpointer, the store and the background workers, and routes receive it through FastAPI dependency injection.

## The agent

[build.py](src/chatup/agents/build.py) creates a LangChain `create_agent` agent with:

- **Model:** `CHAT_MODEL` (default `gpt-4o-mini`)
- **Tool:** a read-only search over the user's saved facts
- **Middleware:** summarization, then a dynamic system prompt that adds long-term memories
- **Checkpointer:** `PostgresSaver`, for short-term memory
- **Store:** `PostgresStore`, for long-term memory

## A chat turn

```mermaid
sequenceDiagram
    participant UI as Frontend
    participant API as Router and service
    participant A as Agent
    participant DB as Postgres
    participant W as Memory workers

    UI->>API: POST /api/threads/{id}/chat/stream
    API->>DB: Check the thread belongs to the user
    API->>A: Stream the new message
    A->>DB: Load the thread's checkpoint
    A->>A: Summarize older messages if too long
    A->>DB: Search long-term memories
    A-->>UI: Reply tokens and tool events
    A->>DB: Save the checkpoint
    API->>W: Schedule memory updates
    API->>DB: Update the thread's timestamp
    API-->>UI: done, then compaction if it happened
    W->>DB: Save memories after a quiet period
```

The agent runs on its own thread. If the browser disconnects, the reply is still finished and saved.

## Short-term memory

Short-term memory is the message history of **one thread**.

- `PostgresSaver` saves the agent's state as checkpoints, keyed by `thread_id`.
- Each turn loads the latest checkpoint, adds the new message and saves the result.
- The history holds user messages, assistant messages, tool calls and tool results. The chat window shows only user and assistant text.
- Checkpoints are looked up by `thread_id` alone, so services check that the thread belongs to the user before reading or writing one.
- Deleting a thread deletes its checkpoints.

## Summarization (compaction)

Compaction replaces the older messages of a thread with one summary and keeps the newest messages as they are. It uses LangChain's `SummarizationMiddleware`.

```
before:  [m1] [m2] ... [m25] [m26] ... [m30]
after:   [summary of m1 to m25] [m26] ... [m30]
```

| | Automatic | Manual ("Compact history") |
|---|---|---|
| When | Before a model call, once the thread reaches `COMPACTION_TRIGGER_TOKENS` (5000) | When the button is pressed, at any size |
| Kept | Newest `COMPACTION_KEEP_MESSAGES` (5) | The same |
| Endpoint | none, part of the chat turn | `POST /api/threads/{id}/compact` |

- A tool call and its result are never split, so the number kept can differ slightly from the setting.
- An earlier summary is folded into the next one.
- The summary is stored as a `HumanMessage` marked `lc_source: summarization`. `is_summary` in [utils.py](src/chatup/agents/utils.py) keeps it out of the chat window, memory search and memory extraction. **Any new code that reads user messages needs the same check.**
- `GET /api/threads/{id}/compaction` returns the summary for the "View summary" button.
- Manual compaction changes nothing if the thread changes while the summary is being written.
- Summarized messages leave the current history. Earlier checkpoints stay in the database until the thread is deleted, but the app doesn't show them.

## Long-term memory

Long-term memory belongs to the **user** and is shared by all their threads. Each item is stored under the namespace `("users", <user_id>, <kind>)`, and is embedded with `text-embedding-3-small` so it can be searched by meaning.

| Kind | Namespace | What it holds | How it changes | How the agent reads it |
|---|---|---|---|---|
| Profile | `profile` | Name, location, job, preferences and so on | One per user, updated in place | Always in the system prompt |
| Procedural | `procedural` | Rules for how to answer | One per user, rewritten | Always in the system prompt |
| Semantic | `semantic` | Single facts about the user | Added and updated, exact duplicates removed | 5 best matches in the prompt, plus the search tool |
| Episodic | `episodic` | A past problem, what was done and the result | Added and updated | 3 best matches in the prompt |

The data shapes are in [agents/schemas.py](src/chatup/agents/schemas.py). The API and UI call the `episodic` namespace `episodes`.

### How memories are written

The agent never writes memories while replying. [memory_runtime.py](src/chatup/agents/memory_runtime.py) does it after the turn:

1. The thread's user and assistant text is queued for four workers, one per kind. Tool messages and the summary are left out.
2. Each worker waits until the thread has been quiet for `MEMORY_DEBOUNCE_SECONDS` (8). A newer message replaces the waiting job.
3. A `MEMORY_MODEL` call extracts the memories and saves them to the store. Semantic, profile and episodic use `langmem`; procedural uses its own prompt.

So a new memory is available a few seconds after a reply. The frontend reloads the memory panel after 12 and 25 seconds.

## Storage

| Data | Tables | Created by |
|---|---|---|
| Users and threads | `chatup_users`, `chatup_threads` | Alembic migrations |
| Short-term memory | `checkpoint*` | `PostgresSaver.setup()` at startup |
| Long-term memory | `store`, `store_vectors` | `PostgresStore.setup()` at startup |

The app, the checkpointer and the store each have their own connection pool. `EMBEDDING_DIMS` must match the embedding model, and changing it means rebuilding `store_vectors`.

## API

| Method and path | Purpose |
|---|---|
| `POST /api/auth/login` | Create the user and main thread if needed |
| `GET, POST /api/threads/` | List or create threads |
| `PATCH, DELETE /api/threads/{id}` | Rename or delete a thread |
| `GET /api/threads/{id}/messages` | Chat history |
| `POST /api/threads/{id}/chat` | Reply in one response |
| `POST /api/threads/{id}/chat/stream` | Reply as server-sent events |
| `GET /api/threads/{id}/compaction` | Current summary |
| `POST /api/threads/{id}/compact` | Compact now |
| `GET /api/memory/`, `GET /api/memory/{kind}` | Saved long-term memories |
| `GET /api/health` | Health check |

### Stream events

Each event is a line `data: {json}` followed by a blank line ([streaming.py](src/chatup/agents/streaming.py)).

| `type` | Fields |
|---|---|
| `start`, `token_start` | none |
| `token` | `content` |
| `tool_call` | `name`, `args_summary` |
| `tool_result` | `name`, `preview` |
| `done` | `reply`, `thread_id` |
| `compaction` | `trigger`, `messages_before`, `messages_after`, `summary_preview` |
| `error` | `message` |

Memories added to the system prompt aren't tool calls, but are also sent as `tool_result` events, named `profile_memory`, `procedural_memory`, `semantic_memory` and `episodic_memory`, so the activity panel shows them.

## Running locally

```bash
docker compose up -d postgres        # database
uv run alembic upgrade head          # user and thread tables
uv run chatup-api                    # backend on port 8000
cd frontend && npm run dev           # frontend on port 5173, proxies /api
```

Copy `.env.example` to `.env` and set `OPENAI_API_KEY` first.

## Known limits

- **No real authentication.** The server trusts the `X-User-Id` header, so anyone who can reach it can act as any user.
- **Pending memory updates are held in the process.** They run on a normal shutdown but are lost if the process is killed.
- **Deleting a thread keeps the memories** learned from it.
- **Temporal** services are defined in `docker-compose.yml`, but the code doesn't use them.
