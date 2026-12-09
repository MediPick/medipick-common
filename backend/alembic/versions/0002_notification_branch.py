"""notifications.pharmacy_id — staff notifications belong to one branch.

Idempotent: safe on a database whose baseline already created the column.
Backfills existing staff notifications from their order's pharmacy.

Revision ID: 0002_notification_branch
Revises: 0001_baseline
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0002_notification_branch"
down_revision: Union[str, None] = "0001_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE notifications ADD COLUMN IF NOT EXISTS pharmacy_id UUID")
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'fk_notifications_pharmacy_id'
            ) THEN
                ALTER TABLE notifications
                    ADD CONSTRAINT fk_notifications_pharmacy_id
                    FOREIGN KEY (pharmacy_id) REFERENCES pharmacies (id) ON DELETE CASCADE;
            END IF;
        END $$;
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_notifications_pharmacy_id ON notifications (pharmacy_id)")
    # Staff notifications that point at an order belong to that order's branch.
    op.execute(
        """
        UPDATE notifications n
        SET pharmacy_id = o.pharmacy_id
        FROM orders o, users u
        WHERE n.pharmacy_id IS NULL
          AND n.order_id = o.id
          AND n.user_id = u.id
          AND u.role IN ('PHARMACIST', 'PHARMACY_STAFF')
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_notifications_pharmacy_id")
    op.execute("ALTER TABLE notifications DROP CONSTRAINT IF EXISTS fk_notifications_pharmacy_id")
    op.execute("ALTER TABLE notifications DROP COLUMN IF EXISTS pharmacy_id")
