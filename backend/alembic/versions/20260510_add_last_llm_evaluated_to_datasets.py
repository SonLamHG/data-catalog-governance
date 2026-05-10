"""add last_llm_evaluated_at to datasets

Revision ID: add_llm_eval_ts
Revises: add_policy_rules_table
Create Date: 2026-05-10 00:05:00.000000
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'add_llm_eval_ts'
down_revision = 'add_policy_rules_table'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('datasets', sa.Column('last_llm_evaluated_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('datasets', 'last_llm_evaluated_at')
