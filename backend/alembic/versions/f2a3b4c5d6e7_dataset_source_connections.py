"""dataset_source_connections — points each dataset at a sample-able source

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-04-29 11:00:00.000000

Phase 1: catalog needs to know WHERE the actual data lives so profiling job
can sample it. Connection types: postgres (Phase 1), snowflake / bigquery /
s3 (Phase 4+).

DSN stored as plain text in Phase 1 — Phase 5 hardening will move to vault.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "f2a3b4c5d6e7"
down_revision: Union[str, Sequence[str], None] = "e1f2a3b4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dataset_source_connections",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("connector_type", sa.String(length=30), nullable=False),  # postgres|snowflake|...
        sa.Column("dsn", sa.Text(), nullable=False),
        sa.Column("source_table", sa.String(length=255), nullable=False),
        sa.Column("primary_key_columns", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("mandatory_columns", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("freshness_column", sa.String(length=100), nullable=True),  # e.g. updated_at
        sa.Column("freshness_sla_days", sa.Integer(), nullable=True),
        sa.Column("sample_size_cap", sa.Integer(), server_default=sa.text("100000"), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dataset_id", name="uq_source_connection_per_dataset"),
        sa.CheckConstraint(
            "connector_type IN ('postgres','snowflake','bigquery','s3','none')",
            name="ck_source_connector_type",
        ),
    )


def downgrade() -> None:
    op.drop_table("dataset_source_connections")
