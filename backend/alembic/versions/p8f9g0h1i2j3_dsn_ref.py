"""Phase 4 Connector — secret store ref column on dataset_source_connections

Revision ID: r0s1t2u3v4w5
Revises: o7e8f9g0h1i2
Create Date: 2026-05-07 14:00:00.000000

  - Add `dsn_ref` (Text, nullable) — holds a secret-store reference like
    `local:postgresql://...` or `fernet:gAAAA...`.
  - Relax `dsn` to nullable so new rows can omit it (the canonical secret is
    in `dsn_ref` after this phase). Existing rows keep their plaintext until
    `scripts/migrate_dsn_to_secret.py` runs and clears them.

A subsequent migration (Phase 5+) drops `dsn` once all environments have
backfilled.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "r0s1t2u3v4w5"
down_revision: Union[str, Sequence[str], None] = "o7e8f9g0h1i2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "dataset_source_connections",
        sa.Column("dsn_ref", sa.Text(), nullable=True),
    )
    op.alter_column(
        "dataset_source_connections",
        "dsn",
        existing_type=sa.Text(),
        nullable=True,
    )


def downgrade() -> None:
    # Best-effort downgrade. If any dsn_ref exists without a backing dsn, the
    # backfill must be reversed manually before this runs (it would fail the
    # NOT NULL constraint).
    op.alter_column(
        "dataset_source_connections",
        "dsn",
        existing_type=sa.Text(),
        nullable=False,
    )
    op.drop_column("dataset_source_connections", "dsn_ref")
