"""Data Protection Impact Assessment (DPIA) table

Revision ID: h4b5c6d7e8f9
Revises: g3a4b5c6d7e8
Create Date: 2026-04-29 16:00:00.000000

Phase 3: Each PII-bearing dataset needs a DPIA before AI use.
A DPIA captures lawful basis, data subjects, risks, mitigations.
Approval lifts the privacy veto on the dataset's readiness assessment.

Aligned with:
  - Vietnam PDPD Decree 13/2023 Art.20 (impact assessment for sensitive PII)
  - GDPR Art.35 (Data Protection Impact Assessment)
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "h4b5c6d7e8f9"
down_revision: Union[str, Sequence[str], None] = "g3a4b5c6d7e8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dpia_assessments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("legal_basis", sa.String(length=50), nullable=False),  # consent | contract | legal_obligation | vital_interest | public_task | legitimate_interest
        sa.Column("data_subjects", postgresql.ARRAY(sa.Text()), nullable=True),  # ["customers", "employees", ...]
        sa.Column("data_categories", postgresql.ARRAY(sa.Text()), nullable=True),  # detected PII types
        sa.Column("risks", sa.Text(), nullable=True),
        sa.Column("mitigations", sa.Text(), nullable=True),
        sa.Column("retention_days", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'draft'"), nullable=False),  # draft | submitted | approved | rejected
        sa.Column("submitted_by", sa.Integer(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.Integer(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('draft','submitted','approved','rejected','expired')",
            name="ck_dpia_status",
        ),
        sa.CheckConstraint(
            "legal_basis IN ('consent','contract','legal_obligation','vital_interest','public_task','legitimate_interest')",
            name="ck_dpia_legal_basis",
        ),
    )
    op.create_index(
        "ix_dpia_dataset_status",
        "dpia_assessments",
        ["dataset_id", "status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_dpia_dataset_status", table_name="dpia_assessments")
    op.drop_table("dpia_assessments")
