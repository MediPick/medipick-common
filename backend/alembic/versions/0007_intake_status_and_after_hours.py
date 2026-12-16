"""Pharmacy intake status (OPEN/BUSY/PAUSED/OFFLINE) and after-hours pre-order SLA fields.

Revision ID: 0007_intake_status_after_hours
Revises: 0006_tiered_strike_policy
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0007_intake_status_after_hours"
down_revision: Union[str, None] = "0006_tiered_strike_policy"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE pharmacies ADD COLUMN IF NOT EXISTS intake_status VARCHAR(20) NOT NULL DEFAULT 'OPEN'"
    )
    op.execute(
        "ALTER TABLE pharmacies ADD COLUMN IF NOT EXISTS intake_status_until TIMESTAMPTZ"
    )
    op.execute(
        "ALTER TABLE pharmacies ADD COLUMN IF NOT EXISTS busy_delay_minutes INTEGER NOT NULL DEFAULT 30"
    )
    # Sync existing offline branches to OFFLINE
    op.execute(
        "UPDATE pharmacies SET intake_status = 'OFFLINE' WHERE is_open = false AND intake_status = 'OPEN'"
    )
    op.execute(
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS sla_buffer_minutes INTEGER NOT NULL DEFAULT 0"
    )
    op.execute(
        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS is_after_hours BOOLEAN NOT NULL DEFAULT false"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE orders DROP COLUMN IF EXISTS is_after_hours")
    op.execute("ALTER TABLE orders DROP COLUMN IF EXISTS sla_buffer_minutes")
    op.execute("ALTER TABLE pharmacies DROP COLUMN IF EXISTS busy_delay_minutes")
    op.execute("ALTER TABLE pharmacies DROP COLUMN IF EXISTS intake_status_until")
    op.execute("ALTER TABLE pharmacies DROP COLUMN IF EXISTS intake_status")
