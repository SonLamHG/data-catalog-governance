"""Trim readiness_assessments_v2 lifecycle: drop draft, in_use, re_certify_required.

Why:
  - `draft` was defined but never created (default state is `computed`).
  - `in_use` was ceremony-only: certified vs in_use had identical behaviour
    (SLA expiry handling, certificate download, weakest-link). Collapse into
    `certified`.
  - `re_certify_required` was a terminal state nothing transitioned to (SLA
    monitor only sets `expired`). Collapse into `expired` — UI keys off
    `state == 'expired'` to show the re-assess CTA.

Migration steps:
  1. UPDATE rows: in_use → certified, draft → computed, re_certify_required → expired.
  2. Replace CHECK constraint with the 5-state vocabulary.

Revision ID: c3b1a2d4f5e6
Revises: d4ab03729825
"""
from alembic import op
import sqlalchemy as sa


revision = "c3b1a2d4f5e6"
down_revision = "d4ab03729825"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Normalise any existing rows that hold a deprecated state.
    bind.execute(
        sa.text("UPDATE readiness_assessments_v2 SET state='certified' WHERE state='in_use'")
    )
    bind.execute(
        sa.text("UPDATE readiness_assessments_v2 SET state='computed' WHERE state='draft'")
    )
    bind.execute(
        sa.text(
            "UPDATE readiness_assessments_v2 SET state='expired' WHERE state='re_certify_required'"
        )
    )

    # 2. Swap the CHECK constraint.
    op.drop_constraint("ck_assessments_v2_state", "readiness_assessments_v2", type_="check")
    op.create_check_constraint(
        "ck_assessments_v2_state",
        "readiness_assessments_v2",
        "state IN ('computed','reviewed','certified','rejected','expired')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_assessments_v2_state", "readiness_assessments_v2", type_="check")
    op.create_check_constraint(
        "ck_assessments_v2_state",
        "readiness_assessments_v2",
        "state IN ('draft','computed','reviewed','certified','rejected','in_use','expired','re_certify_required')",
    )
