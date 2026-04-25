"""lineage_p1_column_lineage

Revision ID: d2e3f4a5b6c7
Revises: c1d2e3f4a5b6
Create Date: 2026-04-25 11:00:00.000000

Adds `column_lineage_edges` table — implements OpenLineage columnLineageFacet.
Each row maps a target column (in the dataset that owns the parent lineage edge)
back to either an internal source column or an external field name.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d2e3f4a5b6c7"
down_revision: Union[str, Sequence[str], None] = "c1d2e3f4a5b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


VALID_TRANSFORMATION_TYPES = ("identity", "transformation", "aggregation", "join", "filter")


def upgrade() -> None:
    op.create_table(
        "column_lineage_edges",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("lineage_edge_id", sa.Integer(), nullable=False),
        sa.Column("source_column_id", sa.Integer(), nullable=True),
        sa.Column("source_field_name", sa.String(length=150), nullable=True),
        sa.Column("target_column_id", sa.Integer(), nullable=False),
        sa.Column("transformation_type", sa.String(length=30), nullable=False),
        sa.Column("transformation_description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["lineage_edge_id"], ["lineage_edges.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["source_column_id"], ["dataset_columns.id"]),
        sa.ForeignKeyConstraint(["target_column_id"], ["dataset_columns.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            f"transformation_type IN {VALID_TRANSFORMATION_TYPES!r}",
            name="ck_column_lineage_edges_transformation_type",
        ),
    )
    op.create_index(
        "ix_column_lineage_edges_lineage_edge_id",
        "column_lineage_edges",
        ["lineage_edge_id"],
        unique=False,
    )
    op.create_index(
        "ix_column_lineage_edges_target_column_id",
        "column_lineage_edges",
        ["target_column_id"],
        unique=False,
    )
    op.create_index(
        "ix_column_lineage_edges_source_column_id",
        "column_lineage_edges",
        ["source_column_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_column_lineage_edges_source_column_id", table_name="column_lineage_edges")
    op.drop_index("ix_column_lineage_edges_target_column_id", table_name="column_lineage_edges")
    op.drop_index("ix_column_lineage_edges_lineage_edge_id", table_name="column_lineage_edges")
    op.drop_table("column_lineage_edges")
