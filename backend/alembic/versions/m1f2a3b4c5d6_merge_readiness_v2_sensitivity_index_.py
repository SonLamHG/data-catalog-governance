"""merge readiness_v2 + sensitivity index branches

Revision ID: m1f2a3b4c5d6
Revises: e4f5a6b7c8d9, f2a3b4c5d6e7
Create Date: 2026-04-29 22:57:28.034688

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'm1f2a3b4c5d6'
down_revision: Union[str, Sequence[str], None] = ('e4f5a6b7c8d9', 'f2a3b4c5d6e7')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
