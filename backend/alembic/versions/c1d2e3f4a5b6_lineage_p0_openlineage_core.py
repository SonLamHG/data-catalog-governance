"""lineage_p0_openlineage_core

Revision ID: c1d2e3f4a5b6
Revises: b3f7a92e1d05
Create Date: 2026-04-25 10:00:00.000000

OpenLineage-aligned subset for `lineage_edges`:
  - run_id (UUID)              : OpenLineage runId
  - job_namespace, job_name    : OpenLineage Job identification
  - created_by_id              : PROV Agent (FK users)
  - transformation_sql         : OpenLineage sqlFacet
  - facets                     : Extensible OpenLineage facets (JSONB)
  - edge_type CHECK constraint : data integrity (LineageEdgeType enum)
  - indexes on hot columns     : query performance

Backfill strategy:
  - Existing edges (mostly from CSV import) → run_id=uuid_generate_v4(),
    job_namespace='ai20k.import', job_name='csv_import', created_by_id=NULL.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c1d2e3f4a5b6"
down_revision: Union[str, Sequence[str], None] = "b3f7a92e1d05"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


VALID_EDGE_TYPES = ("derived", "copied", "aggregated", "filtered", "joined", "unioned", "transformed")


def upgrade() -> None:
    # Ensure pgcrypto for gen_random_uuid() (built-in since PG13). Fallback OK if uuid-ossp present.
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    # 1. Add new columns (nullable first to allow backfill)
    op.add_column(
        "lineage_edges",
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "lineage_edges",
        sa.Column("job_namespace", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "lineage_edges",
        sa.Column("job_name", sa.String(length=150), nullable=True),
    )
    op.add_column(
        "lineage_edges",
        sa.Column("created_by_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "lineage_edges",
        sa.Column("transformation_sql", sa.Text(), nullable=True),
    )
    op.add_column(
        "lineage_edges",
        sa.Column(
            "facets",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )

    op.create_foreign_key(
        "fk_lineage_edges_created_by",
        "lineage_edges",
        "users",
        ["created_by_id"],
        ["id"],
    )

    # 2. Backfill: each legacy edge gets a run_id + import job context
    op.execute(
        """
        UPDATE lineage_edges
        SET run_id = gen_random_uuid(),
            job_namespace = COALESCE(job_namespace, 'ai20k.import'),
            job_name = COALESCE(job_name, 'csv_import')
        WHERE run_id IS NULL
        """
    )

    # 3. Normalize legacy edge_type values that don't match the enum
    op.execute(
        f"""
        UPDATE lineage_edges
        SET edge_type = 'derived'
        WHERE edge_type NOT IN {VALID_EDGE_TYPES!r}
        """
    )

    # 4. Add CHECK constraint for edge_type
    op.create_check_constraint(
        "ck_lineage_edges_edge_type",
        "lineage_edges",
        f"edge_type IN {VALID_EDGE_TYPES!r}",
    )

    # 5. Indexes for hot query paths
    op.create_index(
        "ix_lineage_edges_target_dataset_id", "lineage_edges", ["target_dataset_id"], unique=False
    )
    op.create_index(
        "ix_lineage_edges_source_dataset_id", "lineage_edges", ["source_dataset_id"], unique=False
    )
    op.create_index(
        "ix_lineage_edges_source_system", "lineage_edges", ["source_system"], unique=False
    )
    op.create_index("ix_lineage_edges_run_id", "lineage_edges", ["run_id"], unique=False)
    op.create_index("ix_lineage_edges_job_name", "lineage_edges", ["job_name"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_lineage_edges_job_name", table_name="lineage_edges")
    op.drop_index("ix_lineage_edges_run_id", table_name="lineage_edges")
    op.drop_index("ix_lineage_edges_source_system", table_name="lineage_edges")
    op.drop_index("ix_lineage_edges_source_dataset_id", table_name="lineage_edges")
    op.drop_index("ix_lineage_edges_target_dataset_id", table_name="lineage_edges")

    op.drop_constraint("ck_lineage_edges_edge_type", "lineage_edges", type_="check")
    op.drop_constraint("fk_lineage_edges_created_by", "lineage_edges", type_="foreignkey")

    op.drop_column("lineage_edges", "facets")
    op.drop_column("lineage_edges", "transformation_sql")
    op.drop_column("lineage_edges", "created_by_id")
    op.drop_column("lineage_edges", "job_name")
    op.drop_column("lineage_edges", "job_namespace")
    op.drop_column("lineage_edges", "run_id")
