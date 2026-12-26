"""add user_id index to threads

Revision ID: d419668be639
Revises: a588a8dfc181
Create Date: 2026-12-26 13:37:15.013311

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd419668be639'
down_revision: Union[str, Sequence[str], None] = 'a588a8dfc181'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # if_not_exists: some databases got this index from an earlier a588a8dfc181.
    op.create_index(
        "ix_chatup_threads_user_id",
        "chatup_threads",
        ["user_id"],
        if_not_exists=True,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_chatup_threads_user_id", table_name="chatup_threads")
