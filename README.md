# ChatUp

A chat app whose AI agent remembers you. It keeps the history of each conversation, learns facts and preferences across conversations, and summarizes long threads.

**Backend:** FastAPI, LangChain, LangGraph, langmem and Postgres with pgvector
**Frontend:** React, TypeScript and Vite

## Features

- Several chat threads per user, with replies streamed as they're written
- **Short-term memory:** each thread's history is saved in Postgres
- **Long-term memory:** profile, facts, past episodes and response rules, shared across threads and shown in a memory panel
- **Summarization:** older messages are compacted automatically, or with the "Compact history" button

How it all fits together is described in [Architecture.md](Architecture.md).

## Prerequisites

- Python 3.12 or newer and [uv](https://docs.astral.sh/uv/)
- Node.js 20 or newer
- Docker, for Postgres
- An OpenAI API key

## Setup

Run these from the project root.

```bash
uv sync                              # install backend packages
cp .env.example .env                 # then set OPENAI_API_KEY in .env
docker compose up -d postgres        # start the database
uv run alembic upgrade head          # create the user and thread tables
cd frontend && npm install           # install frontend packages
```

The memory and checkpoint tables are created when the backend starts.

## Run

Start each server in its own terminal, from the project root.

```bash
uv run chatup-api                    # backend: http://localhost:8000
```

```bash
cd frontend && npm run dev           # frontend: http://localhost:5173
```

Open the frontend and enter any user ID. If port 5173 is taken, Vite uses the next free port and prints it. The API docs are at http://localhost:8000/docs.

> **Note:** there is no real authentication. The backend trusts the `X-User-Id` header, so run it only on your own machine.

## Configuration

Settings are read from `.env`.

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | none | Required |
| `CHAT_MODEL` | `gpt-4o-mini` | Replies and summaries |
| `MEMORY_MODEL` | `gpt-4o-mini` | Extracting memories |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Memory search |
| `EMBEDDING_DIMS` | `1536` | Must match the embedding model |
| `MEMORY_DEBOUNCE_SECONDS` | `8` | Quiet time before memories are saved |
| `COMPACTION_TRIGGER_TOKENS` | `8000` | Thread size that starts summarization |
| `COMPACTION_KEEP_MESSAGES` | `10` | Newest messages left unsummarized |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `chatup` | Database login and name |
| `POSTGRES_HOST`, `POSTGRES_PORT` | `localhost`, `5432` | Database address |
| `POSTGRES_POOL_MIN_SIZE`, `POSTGRES_POOL_MAX_SIZE` | `1`, `8` | Connection pool size |

## Project layout

```
src/chatup/
  api/            FastAPI app and routers
  services/       Use cases and ownership checks
  agents/         Agent, memory, summarization and streaming
  repositories/   SQL for users and threads
  schemas/        Request and response models
  config/         Settings
frontend/src/     React app
alembic/          Database migrations
```

## Database migrations (Alembic)

Run these from the project root. Postgres must be running, with its `POSTGRES_*` settings in `.env` (see `.env.example`).

### 1. Initialize Alembic

```bash
uv run alembic init alembic
```

This is needed only once per project. This repository already has `alembic.ini` and `alembic/`, so skip this step here.

### 2. Create the first migration

```bash
uv run alembic revision -m "Create users table"
```

This creates an empty migration file in `alembic/versions/`. Add the table changes to its `upgrade()` and `downgrade()` functions.

This repository already has the users table migration, so skip this step too.

### 3. Apply the migration

```bash
uv run alembic upgrade head
```
