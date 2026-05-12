"""add access_requests table for viewer dataset access workflow

Revision ID: o7d8e9f0g1h2
Revises: n6d7e8f9g0h1
Create Date: 2026-05-07 00:00:00.000000

Viewers can request access to confidential/restricted datasets.
Admins and data stewards review and approve or reject requests.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "o7d8e9f0g1h2"
down_revision: Union[str, Sequence[str], None] = "n6d7e8f9g0h1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "access_requests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("requester_id", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("intended_use", sa.Text(), nullable=False),
        sa.Column("urgency", sa.String(length=10), server_default=sa.text("'medium'"), nullable=False),
        sa.Column("status", sa.String(length=10), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["dataset_id"], ["datasets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requester_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("urgency IN ('low','medium','high')", name="ck_access_request_urgency"),
        sa.CheckConstraint("status IN ('pending','approved','rejected')", name="ck_access_request_status"),
    )
    op.create_index("ix_access_requests_dataset", "access_requests", ["dataset_id"], unique=False)
    op.create_index("ix_access_requests_requester", "access_requests", ["requester_id"], unique=False)
    op.create_index("ix_access_requests_status", "access_requests", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_access_requests_status", table_name="access_requests")
    op.drop_index("ix_access_requests_requester", table_name="access_requests")
    op.drop_index("ix_access_requests_dataset", table_name="access_requests")
    op.drop_table("access_requests")
