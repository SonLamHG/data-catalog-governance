"""merge_enrichment_into_main

Revision ID: 7b39f430aaf4
Revises: s1t2u3v4w5x6, s2h3i4j5k6l7
Create Date: 2026-05-10 11:01:20.936697

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7b39f430aaf4'
down_revision: Union[str, Sequence[str], None] = ('s1t2u3v4w5x6', 's2h3i4j5k6l7')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
