"""add_index_sensitivity_classifications

Revision ID: e4f5a6b7c8d9
Revises: b3f7a92e1d05
Create Date: 2026-04-29 00:00:00.000000

Adds composite index on (dataset_id, classified_at DESC) for fast
"latest classification per dataset" queries used in dataset detail views.
Also adds index on review_status for pending-review dashboard queries.
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'e4f5a6b7c8d9'
down_revision: Union[str, Sequence[str], None] = 'b3f7a92e1d05'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add performance indexes to sensitivity_classifications."""
    op.create_index(
        'ix_sensitivity_classifications_dataset_classified_at',
        'sensitivity_classifications',
        ['dataset_id', 'classified_at'],
        postgresql_ops={'classified_at': 'DESC'},
    )
    op.create_index(
        'ix_sensitivity_classifications_review_status',
        'sensitivity_classifications',
        ['review_status'],
    )


def downgrade() -> None:
    """Remove performance indexes from sensitivity_classifications."""
    op.drop_index('ix_sensitivity_classifications_review_status', table_name='sensitivity_classifications')
    op.drop_index('ix_sensitivity_classifications_dataset_classified_at', table_name='sensitivity_classifications')
