# ChatUp (backend course)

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
