"""Create dataset_enrichments table

Revision ID: r1g2h3i4j5k6
Revises: q9g0h1i2j3k4
Create Date: 2026-05-09 00:00:00.000000

Adds dataset_enrichments table to store LLM-generated metadata enrichments
for datasets, including business_description, suggested tags, owner team,
and use case summary with model and prompt versioning.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'r1g2h3i4j5k6'
down_revision: Union[str, Sequence[str], None] = 'q9g0h1i2j3k4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create dataset_enrichments table."""
    op.create_table(
        'dataset_enrichments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('dataset_id', sa.Integer(), nullable=False),
        sa.Column('business_description', sa.Text(), nullable=True),
        sa.Column('tags_json', postgresql.JSONB(), nullable=True),
        sa.Column('suggested_owner_team', sa.String(255), nullable=True),
        sa.Column('use_case_summary', sa.Text(), nullable=True),
        sa.Column('model_version', sa.String(100), nullable=False, server_default='gpt-4o'),
        sa.Column('prompt_version', sa.String(100), nullable=False, server_default='enrichment-v1'),
        sa.Column('enriched_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['dataset_id'], ['datasets.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('dataset_id', name='uq_dataset_enrichments_dataset_id')
    )
    op.create_index(sa.text('ix_dataset_enrichments_dataset_id'), 'dataset_enrichments', ['dataset_id'], unique=True)


def downgrade() -> None:
    """Drop dataset_enrichments table."""
    op.drop_index('ix_dataset_enrichments_dataset_id', table_name='dataset_enrichments')
    op.drop_table('dataset_enrichments')
