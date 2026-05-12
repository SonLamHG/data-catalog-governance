"""add description column to api_keys

Revision ID: q9r0s1t2u3v4
Revises: p8f9g0h1i2j3
Create Date: 2026-05-09 00:00:00.000000

Adds an optional description field to api_keys so users can document
what each key is used for (e.g. which project, notebook, or service).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "q9r0s1t2u3v4"
down_revision: Union[str, Sequence[str], None] = "q9f0g1h2i3j4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("api_keys", sa.Column("description", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("api_keys", "description")
