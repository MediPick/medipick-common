"""Add image column to medicine_categories.

Idempotent: safe on a database whose baseline already created the column.

Revision ID: 0004_medicine_category_image
Revises: 0003_pharmacy_bank_branch_code
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0004_medicine_category_image"
down_revision: Union[str, None] = "0003_pharmacy_bank_branch_code"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE medicine_categories "
        "ADD COLUMN IF NOT EXISTS image TEXT"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE medicine_categories "
        "DROP COLUMN IF EXISTS image"
    )
