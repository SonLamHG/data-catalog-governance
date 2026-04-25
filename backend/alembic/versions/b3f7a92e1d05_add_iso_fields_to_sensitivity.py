"""add_iso_fields_to_sensitivity_classifications

Revision ID: b3f7a92e1d05
Revises: 2aceb8719c94
Create Date: 2026-04-23 00:00:00.000000

Adds 4 columns to support ISO/IEC 27001:2022, 27701:2019, and 38505-1:2017 compliance:
  - personal_data_category  : ISO 27701 §7.3/§7.4 PII categorisation
  - iso_controls            : List of applicable ISO controls (JSONB)
  - applicable_regulations  : List of applicable regulations, e.g. GDPR, PDPA, PCI-DSS (JSONB)
  - handling_instructions   : ISO 27002:2022 A.5.13 data handling instructions
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'b3f7a92e1d05'
down_revision: Union[str, Sequence[str], None] = '2aceb8719c94'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add ISO compliance fields to sensitivity_classifications."""
    op.add_column(
        'sensitivity_classifications',
        sa.Column('personal_data_category', sa.String(length=30), nullable=True),
    )
    op.add_column(
        'sensitivity_classifications',
        sa.Column('iso_controls', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        'sensitivity_classifications',
        sa.Column('applicable_regulations', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        'sensitivity_classifications',
        sa.Column('handling_instructions', sa.Text(), nullable=True),
    )


def downgrade() -> None:
    """Remove ISO compliance fields from sensitivity_classifications."""
    op.drop_column('sensitivity_classifications', 'handling_instructions')
    op.drop_column('sensitivity_classifications', 'applicable_regulations')
    op.drop_column('sensitivity_classifications', 'iso_controls')
    op.drop_column('sensitivity_classifications', 'personal_data_category')
