from __future__ import annotations

from functools import lru_cache

from psycopg.rows import DictRow, RowFactory, dict_row
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    postgres_user: str = "chatup"
    postgres_password: str = "chatup"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "chatup"
    postgres_pool_min_size: int = 1
    postgres_pool_max_size: int = 8
    postgres_pool_open: bool = True

    openai_api_key: str = ""
    memory_model: str = "gpt-4o-mini"
    chat_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    # Must match the model. Changing it needs the store_vectors table rebuilt.
    embedding_dims: int = 1536

    memory_debounce_seconds: float = 8.0

    # Once a thread's messages reach this many tokens, older ones are summarized.
    compaction_trigger_tokens: int = 8000
    # How many of the newest messages are kept as they are.
    compaction_keep_messages: int = 10

    @property
    def postgres_row_factory(self) -> RowFactory[DictRow]:
        """Return rows as dicts keyed by column name."""
        return dict_row

    @property
    def database_url(self) -> str:
        """URL for SQLAlchemy and Alembic."""
        return self._build_url("postgresql+psycopg")

    @property
    def psycopg_url(self) -> str:
        """URL for connecting with psycopg directly."""
        # SQLAlchemy leaves spaces unencoded, which libpq rejects.
        return self._build_url("postgresql").replace(" ", "%20")

    def _build_url(self, drivername: str) -> str:
        return URL.create(
            drivername=drivername,
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        ).render_as_string(hide_password=False)


@lru_cache
def get_settings() -> Settings:
    return Settings()
