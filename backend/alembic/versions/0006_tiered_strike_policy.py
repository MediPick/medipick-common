"""Tiered 3-strike no-show, rolling window escalation, and good-faith pickup recovery.

Revision ID: 0006_tiered_strike_policy
Revises: 0005_customer_governance
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0006_tiered_strike_policy"
down_revision: Union[str, None] = "0005_customer_governance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS lockout_count_window SMALLINT NOT NULL DEFAULT 0"
    )
    op.execute(
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS lockout_window_started_at TIMESTAMPTZ"
    )
    op.execute(
        "ALTER TABLE customers ADD COLUMN IF NOT EXISTS consecutive_pickups SMALLINT NOT NULL DEFAULT 0"
    )
    op.execute("ALTER TABLE customers ALTER COLUMN strike_limit SET DEFAULT 3")
    op.execute("UPDATE customers SET strike_limit = 3 WHERE strike_limit = 5")


def downgrade() -> None:
    op.execute("UPDATE customers SET strike_limit = 5 WHERE strike_limit = 3")
    op.execute("ALTER TABLE customers ALTER COLUMN strike_limit SET DEFAULT 5")
    op.execute("ALTER TABLE customers DROP COLUMN IF EXISTS consecutive_pickups")
    op.execute("ALTER TABLE customers DROP COLUMN IF EXISTS lockout_window_started_at")
    op.execute("ALTER TABLE customers DROP COLUMN IF EXISTS lockout_count_window")
