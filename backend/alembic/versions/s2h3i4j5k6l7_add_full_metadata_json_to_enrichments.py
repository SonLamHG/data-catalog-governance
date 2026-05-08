"""Add full_metadata_json column to dataset_enrichments table

Revision ID: s2h3i4j5k6l7
Revises: r1g2h3i4j5k6
Create Date: 2026-05-09 00:00:01.000000

Adds full_metadata_json JSONB column to store complete enrichment output
from metadata_service for comprehensive metadata persistence.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 's2h3i4j5k6l7'
down_revision: Union[str, Sequence[str], None] = 'r1g2h3i4j5k6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add full_metadata_json column to dataset_enrichments."""
    op.add_column(
        'dataset_enrichments',
        sa.Column('full_metadata_json', postgresql.JSONB(), nullable=True)
    )


def downgrade() -> None:
    """Remove full_metadata_json column from dataset_enrichments."""
    op.drop_column('dataset_enrichments', 'full_metadata_json')
