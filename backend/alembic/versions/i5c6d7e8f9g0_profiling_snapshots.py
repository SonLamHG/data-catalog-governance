"""profiling_snapshots — per-column distribution stats for drift detection

Revision ID: i5c6d7e8f9g0
Revises: h4b5c6d7e8f9
Create Date: 2026-04-30 09:00:00.000000

Phase 4: each profiling run captures per-column statistics into a snapshot.
Snapshots are JSON (no raw data) — safe to store in catalog DB without
exposing source PII. PSI drift is computed by comparing two snapshots.

A snapshot is `is_baseline=true` when chosen as the reference distribution.
Auto-baseline rule (Phase 4): the 3rd successful snapshot per dataset is
auto-promoted using its median pillar A score. Steward can override later.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "i5c6d7e8f9g0"
down_revision: Union[str, Sequence[str], None] = "h4b5c6d7e8f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "profiling_snapshots",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("assessment_id", sa.BigInteger(), nullable=True),  # link to readiness_assessment_v2
        sa.Column("total_rows", sa.BigInteger(), nullable=False),
        sa.Column("sample_size", sa.Integer(), nullable=False),
        sa.Column("column_stats", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        # column_stats shape:
        # {
        #   "<column_name>": {
        #     "type": "numeric"|"categorical",
        #     "null_ratio": 0.0,
        #     "distinct_count": 100,
        #     "histogram": {                  # numeric: equal-width bins
        #       "bin_edges": [0, 10, 20, ...],
        #       "bin_counts": [5, 12, ...]
        #     },
        #     "value_counts": {"A": 100, "B": 50, ...}  # categorical: top-K
        #   },
        #   ...
        # }
        sa.Column("is_baseline", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("baseline_promoted_by", sa.Integer(), nullable=True),
        sa.Column("baseline_promoted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("baseline_promote_reason", sa.Text(), nullable=True),
        sa.Column(
            "captured_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assessment_id"], ["readiness_assessments_v2.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["baseline_promoted_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_snapshots_dataset_captured",
        "profiling_snapshots",
        ["dataset_id", "captured_at"],
        unique=False,
    )
    op.create_index(
        "ix_snapshots_baseline",
        "profiling_snapshots",
        ["dataset_id", "is_baseline"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_snapshots_baseline", table_name="profiling_snapshots")
    op.drop_index("ix_snapshots_dataset_captured", table_name="profiling_snapshots")
    op.drop_table("profiling_snapshots")
