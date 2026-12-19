"""Pinned favorite pharmacies (up to 3 regular dispensaries per customer).

Revision ID: 0008_pinned_pharmacies
Revises: 0007_intake_status_after_hours
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0008_pinned_pharmacies"
down_revision: Union[str, None] = "0007_intake_status_after_hours"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE favorite_pharmacies ADD COLUMN IF NOT EXISTS is_pinned BOOLEAN NOT NULL DEFAULT false"
    )
    op.execute(
        "ALTER TABLE favorite_pharmacies ADD COLUMN IF NOT EXISTS pinned_at TIMESTAMPTZ"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE favorite_pharmacies DROP COLUMN IF EXISTS pinned_at")
    op.execute("ALTER TABLE favorite_pharmacies DROP COLUMN IF EXISTS is_pinned")
