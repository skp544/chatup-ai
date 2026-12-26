"""SQLAlchemy models.

Import every model module here so its table is registered on Base.metadata
and picked up by Alembic autogenerate.
"""

from chatup.models.base import Base

__all__ = ["Base"]
