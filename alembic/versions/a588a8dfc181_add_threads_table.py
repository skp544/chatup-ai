"""add threads table

Revision ID: a588a8dfc181
Revises: b35aab452fbc
Create Date: 2026-12-26 13:34:34.746921

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a588a8dfc181'
down_revision: Union[str, Sequence[str], None] = 'b35aab452fbc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "chatup_threads",
        sa.Column("thread_id", sa.Text(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Text(),
            sa.ForeignKey("chatup_users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.Text(), server_default="New Chat", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("chatup_threads")
