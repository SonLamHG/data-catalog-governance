"""Phase 2 Connector — health tracking columns on dataset_source_connections

Revision ID: o7e8f9g0h1i2
Revises: n6d7e8f9g0h1
Create Date: 2026-05-07 12:00:00.000000

Adds 3 nullable columns so health-check API + scheduled crawler (Phase 5) can
record per-connection liveness without joining a separate table.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "o7e8f9g0h1i2"
down_revision: Union[str, Sequence[str], None] = "n6d7e8f9g0h1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "dataset_source_connections",
        sa.Column("last_health_check_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "dataset_source_connections",
        sa.Column("last_health_status", sa.String(length=30), nullable=True),
    )
    op.add_column(
        "dataset_source_connections",
        sa.Column("last_health_error", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("dataset_source_connections", "last_health_error")
    op.drop_column("dataset_source_connections", "last_health_status")
    op.drop_column("dataset_source_connections", "last_health_check_at")
