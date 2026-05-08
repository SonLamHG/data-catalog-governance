"""Phase 6 Connector — allow 'csv' as a connector_type

Revision ID: q9g0h1i2j3k4
Revises: p8f9g0h1i2j3
Create Date: 2026-05-07 16:00:00.000000

The original constraint locks `connector_type` to a fixed enum. Phase 6 adds
`csv` so uploaded CSV files can register as a `dataset_source_connections`
row and use the same readiness/profiling pipeline as live DB sources.

Postgres CHECK constraints can't be modified in place; drop + recreate.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "q9g0h1i2j3k4"
down_revision: Union[str, Sequence[str], None] = "p8f9g0h1i2j3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_source_connector_type",
        "dataset_source_connections",
        type_="check",
    )
    op.create_check_constraint(
        "ck_source_connector_type",
        "dataset_source_connections",
        "connector_type IN ('postgres','snowflake','bigquery','s3','csv','none')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_source_connector_type",
        "dataset_source_connections",
        type_="check",
    )
    op.create_check_constraint(
        "ck_source_connector_type",
        "dataset_source_connections",
        "connector_type IN ('postgres','snowflake','bigquery','s3','none')",
    )
