"""add policy_rules table

Revision ID: add_policy_rules_table
Revises: s2h3i4j5k6l7
Create Date: 2026-05-10 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'add_policy_rules_table'
down_revision = 's2h3i4j5k6l7'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'policy_rules',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('name', sa.String(length=100), nullable=False, unique=True),
        sa.Column('label', sa.String(length=200), nullable=True),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('severity', sa.String(length=30), nullable=True),
        sa.Column('params', sa.JSON(), nullable=True),
        sa.Column('updated_by', sa.Integer(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
    )


def downgrade():
    op.drop_table('policy_rules')
