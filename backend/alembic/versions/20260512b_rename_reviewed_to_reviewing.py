"""Rename readiness_assessments_v2 state `reviewed` -> `reviewing`.

`reviewed` reads as past-tense ("done"); the state is actually a holding
state waiting for Steward/DQO to approve or reject. `reviewing`
("being reviewed") matches the semantics, drives a clearer UI
(Approve / Reject buttons), and aligns with the audit narrative.

Revision ID: f8a2c4d6e9b1
Revises: c3b1a2d4f5e6
"""
from alembic import op
import sqlalchemy as sa


revision = "f8a2c4d6e9b1"
down_revision = "c3b1a2d4f5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    # Drop the constraint first so the UPDATE can land on the new value.
    op.drop_constraint("ck_assessments_v2_state", "readiness_assessments_v2", type_="check")
    bind.execute(
        sa.text("UPDATE readiness_assessments_v2 SET state='reviewing' WHERE state='reviewed'")
    )
    op.create_check_constraint(
        "ck_assessments_v2_state",
        "readiness_assessments_v2",
        "state IN ('computed','reviewing','certified','rejected','expired')",
    )


def downgrade() -> None:
    bind = op.get_bind()
    op.drop_constraint("ck_assessments_v2_state", "readiness_assessments_v2", type_="check")
    bind.execute(
        sa.text("UPDATE readiness_assessments_v2 SET state='reviewed' WHERE state='reviewing'")
    )
    op.create_check_constraint(
        "ck_assessments_v2_state",
        "readiness_assessments_v2",
        "state IN ('computed','reviewed','certified','rejected','expired')",
    )
