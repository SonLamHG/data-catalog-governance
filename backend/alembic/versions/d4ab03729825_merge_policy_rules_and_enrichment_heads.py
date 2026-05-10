"""merge policy rules and enrichment heads

Revision ID: d4ab03729825
Revises: 7b39f430aaf4, add_llm_eval_ts
Create Date: 2026-05-10 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4ab03729825'
down_revision: Union[str, Sequence[str], None] = ('7b39f430aaf4', 'add_llm_eval_ts')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
