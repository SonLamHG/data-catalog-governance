"""readiness_v2_tables — Pillar A-E framework, profiles, measure registry, evidence

Revision ID: e1f2a3b4c5d6
Revises: d2e3f4a5b6c7
Create Date: 2026-04-29 09:00:00.000000

Phase 0 of AI-Readiness v2 (ISO/IEC 5259-aligned).

Adds 5 new tables in parallel with legacy `readiness_assessments`/`readiness_dimension_scores`:
  - readiness_profiles         : 4 use-case profiles (ml_training/inference, analytics_bi, exploration)
  - readiness_measures         : registry of ~35 measures across 5 pillars (A-E)
  - readiness_assessments_v2   : per-(dataset, profile) assessment with tier+score+state+veto
  - readiness_measure_results  : granular per-measure result with evidence pointer
  - readiness_evidence         : attachments (documents, scan reports) backing asserted measures

Legacy tables remain untouched until Phase 5 cutover.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "e1f2a3b4c5d6"
down_revision: Union[str, Sequence[str], None] = "d2e3f4a5b6c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "readiness_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("pillar_weights", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("measure_weights", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_readiness_profiles_code"),
    )

    op.create_table(
        "readiness_measures",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("pillar", sa.String(length=1), nullable=False),  # A-E
        sa.Column("name_vi", sa.String(length=200), nullable=False),
        sa.Column("name_en", sa.String(length=200), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("method", sa.String(length=20), nullable=False),  # computed|asserted|inferred
        sa.Column("unit", sa.String(length=50), nullable=True),
        sa.Column("tier_thresholds", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("is_hard_veto", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("veto_condition", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("compliance_tags", postgresql.ARRAY(sa.Text()), nullable=True),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_readiness_measures_code"),
        sa.CheckConstraint("pillar IN ('A','B','C','D','E')", name="ck_readiness_measures_pillar"),
        sa.CheckConstraint(
            "method IN ('computed','asserted','inferred')",
            name="ck_readiness_measures_method",
        ),
    )
    op.create_index(
        "ix_readiness_measures_pillar", "readiness_measures", ["pillar"], unique=False
    )

    op.create_table(
        "readiness_assessments_v2",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column("tier", sa.SmallInteger(), nullable=False),  # 0-5
        sa.Column("score", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("veto_failed", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("pillar_scores", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "state",
            sa.String(length=20),
            server_default=sa.text("'computed'"),
            nullable=False,
        ),
        sa.Column("certified_by", sa.Integer(), nullable=True),
        sa.Column("certified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("computed_by", sa.String(length=50), nullable=True),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["profile_id"], ["readiness_profiles.id"]),
        sa.ForeignKeyConstraint(["certified_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("tier >= 0 AND tier <= 5", name="ck_assessments_v2_tier_range"),
        sa.CheckConstraint(
            "state IN ('draft','computed','reviewed','certified','rejected','in_use','expired','re_certify_required')",
            name="ck_assessments_v2_state",
        ),
    )
    op.create_index(
        "ix_assessments_v2_dataset_profile",
        "readiness_assessments_v2",
        ["dataset_id", "profile_id"],
        unique=False,
    )
    op.create_index(
        "ix_assessments_v2_computed_at",
        "readiness_assessments_v2",
        ["computed_at"],
        unique=False,
    )

    op.create_table(
        "readiness_measure_results",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("assessment_id", sa.BigInteger(), nullable=False),
        sa.Column("measure_id", sa.Integer(), nullable=False),
        sa.Column("tier", sa.SmallInteger(), nullable=False),
        sa.Column("score", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("raw_value", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("method_used", sa.String(length=20), nullable=True),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["assessment_id"], ["readiness_assessments_v2.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["measure_id"], ["readiness_measures.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "assessment_id", "measure_id", name="uq_measure_result_per_assessment"
        ),
        sa.CheckConstraint("tier >= 0 AND tier <= 5", name="ck_measure_results_tier_range"),
    )
    op.create_index(
        "ix_measure_results_assessment",
        "readiness_measure_results",
        ["assessment_id"],
        unique=False,
    )

    op.create_table(
        "readiness_evidence",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("measure_result_id", sa.BigInteger(), nullable=True),
        sa.Column("evidence_type", sa.String(length=50), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("uploaded_by", sa.Integer(), nullable=True),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(
            ["measure_result_id"], ["readiness_measure_results.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("readiness_evidence")
    op.drop_index("ix_measure_results_assessment", table_name="readiness_measure_results")
    op.drop_table("readiness_measure_results")
    op.drop_index("ix_assessments_v2_computed_at", table_name="readiness_assessments_v2")
    op.drop_index("ix_assessments_v2_dataset_profile", table_name="readiness_assessments_v2")
    op.drop_table("readiness_assessments_v2")
    op.drop_index("ix_readiness_measures_pillar", table_name="readiness_measures")
    op.drop_table("readiness_measures")
    op.drop_table("readiness_profiles")
