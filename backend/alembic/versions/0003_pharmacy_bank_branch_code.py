"""Add branch codes to pharmacy settlement bank details.

Revision ID: 0003_pharmacy_bank_branch_code
Revises: 0002_notification_branch
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0003_pharmacy_bank_branch_code"
down_revision: Union[str, None] = "0002_notification_branch"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE pharmacy_bank_details "
        "ADD COLUMN IF NOT EXISTS branch_code VARCHAR(20)"
    )


def downgrade() -> None:
    op.drop_column("pharmacy_bank_details", "branch_code")
