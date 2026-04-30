"""seed dqo + auditor roles for Phase 2 governance

Revision ID: g3a4b5c6d7e8
Revises: m1f2a3b4c5d6
Create Date: 2026-04-29 14:00:00.000000

Adds two roles to the static `roles` table:
  - dqo: Data Quality Officer — can certify Tier 3-5, gates restricted data
  - auditor: read-only governance role for compliance reviews

Idempotent: uses ON CONFLICT DO NOTHING so re-running is safe.
"""
from typing import Sequence, Union

from alembic import op

revision: str = "g3a4b5c6d7e8"
down_revision: Union[str, Sequence[str], None] = "m1f2a3b4c5d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO roles (name) VALUES ('dqo'), ('auditor') "
        "ON CONFLICT (name) DO NOTHING"
    )


def downgrade() -> None:
    op.execute("DELETE FROM roles WHERE name IN ('dqo', 'auditor')")
