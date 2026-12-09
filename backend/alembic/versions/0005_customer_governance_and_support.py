"""Customer governance, complaint escalation, async support, privacy requests, content reports & platform announcements.

Idempotent: safe on both fresh databases (where 0001_baseline creates new tables)
and existing databases stamped at 0001..0004.

Revision ID: 0005_customer_governance
Revises: 0004_medicine_category_image
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

revision: str = "0005_customer_governance"
down_revision: Union[str, None] = "0004_medicine_category_image"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Users & Customers lifecycle columns
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS account_status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE'")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS status_reason TEXT")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS deactivated_at TIMESTAMPTZ")
    op.execute(
        """
        UPDATE users
        SET account_status = 'SUSPENDED'
        WHERE is_active = FALSE AND account_status = 'ACTIVE'
        """
    )

    op.execute("ALTER TABLE customers ADD COLUMN IF NOT EXISTS restriction_reason TEXT")

    # 2. Prescriptions & OrderRatings metadata
    op.execute("ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS purged_at TIMESTAMPTZ")
    op.execute("ALTER TABLE order_ratings ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ")

    # 3. Pharmacies & Compliance Documents
    op.execute("ALTER TABLE pharmacies ADD COLUMN IF NOT EXISTS deactivated_at TIMESTAMPTZ")
    op.execute("ALTER TABLE pharmacies ADD COLUMN IF NOT EXISTS deactivation_reason TEXT")
    op.execute("ALTER TABLE pharmacies ADD COLUMN IF NOT EXISTS closure_requested_at TIMESTAMPTZ")

    op.execute("ALTER TABLE pharmacy_compliance_documents ADD COLUMN IF NOT EXISTS license_number VARCHAR(100)")
    op.execute("ALTER TABLE pharmacy_compliance_documents ADD COLUMN IF NOT EXISTS expiry_date DATE")
    op.execute(
        "UPDATE pharmacy_compliance_documents SET status = 'pending_review' WHERE status = 'PENDING'"
    )

    # 4. Issues: widen status + add customer resolution & escalation columns
    op.execute("ALTER TABLE issues ALTER COLUMN status TYPE VARCHAR(30)")
    op.execute("ALTER TABLE issues ADD COLUMN IF NOT EXISTS customer_response_status VARCHAR(20)")
    op.execute("ALTER TABLE issues ADD COLUMN IF NOT EXISTS customer_response_note TEXT")
    op.execute("ALTER TABLE issues ADD COLUMN IF NOT EXISTS customer_evidence_keys JSONB NOT NULL DEFAULT '[]'::jsonb")
    op.execute("ALTER TABLE issues ADD COLUMN IF NOT EXISTS customer_responded_at TIMESTAMPTZ")
    op.execute("ALTER TABLE issues ADD COLUMN IF NOT EXISTS escalated_at TIMESTAMPTZ")
    op.execute("ALTER TABLE issues ADD COLUMN IF NOT EXISTS escalation_reason TEXT")
    op.execute("ALTER TABLE issues ADD COLUMN IF NOT EXISTS escalation_evidence_keys JSONB NOT NULL DEFAULT '[]'::jsonb")
    op.execute("ALTER TABLE issues ADD COLUMN IF NOT EXISTS admin_decision_note TEXT")
    op.execute("ALTER TABLE issues ADD COLUMN IF NOT EXISTS admin_decided_at TIMESTAMPTZ")
    op.execute("ALTER TABLE issues ADD COLUMN IF NOT EXISTS events JSONB NOT NULL DEFAULT '[]'::jsonb")

    # 5. Notifications: widen notification_type & add deep-link target metadata
    op.execute("ALTER TABLE notifications ALTER COLUMN notification_type TYPE VARCHAR(40)")
    op.execute("ALTER TABLE notifications ADD COLUMN IF NOT EXISTS target_type VARCHAR(40)")
    op.execute("ALTER TABLE notifications ADD COLUMN IF NOT EXISTS target_id UUID")

    # 6. Pharmacy Support Messages (threaded async support for pharmacies)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS pharmacy_support_messages (
            id UUID PRIMARY KEY,
            ticket_id UUID NOT NULL REFERENCES pharmacy_support_tickets(id) ON DELETE CASCADE,
            sender_type VARCHAR(20) NOT NULL,
            sender_name VARCHAR(100) NOT NULL,
            message TEXT NOT NULL,
            attachment_url TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_pharmacy_support_messages_ticket_id "
        "ON pharmacy_support_messages (ticket_id)"
    )

    # 7. Customer Support Tickets & Messages
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS customer_support_tickets (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            customer_id UUID REFERENCES customers(id) ON DELETE SET NULL,
            order_id UUID REFERENCES orders(id) ON DELETE SET NULL,
            ticket_number VARCHAR(50) NOT NULL UNIQUE,
            category VARCHAR(60) NOT NULL,
            subject VARCHAR(255) NOT NULL,
            description TEXT NOT NULL,
            attachment_keys JSONB NOT NULL DEFAULT '[]'::jsonb,
            status VARCHAR(30) NOT NULL DEFAULT 'OPEN',
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_customer_support_tickets_user_id ON customer_support_tickets (user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_customer_support_tickets_status ON customer_support_tickets (status)")

    op.execute(
        """
        CREATE TABLE IF NOT EXISTS customer_support_messages (
            id UUID PRIMARY KEY,
            ticket_id UUID NOT NULL REFERENCES customer_support_tickets(id) ON DELETE CASCADE,
            sender_role VARCHAR(20) NOT NULL,
            sender_name VARCHAR(120) NOT NULL,
            message TEXT NOT NULL,
            attachment_keys JSONB NOT NULL DEFAULT '[]'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_customer_support_messages_ticket_id ON customer_support_messages (ticket_id)")

    # 8. Privacy Requests
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS privacy_requests (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            customer_id UUID REFERENCES customers(id) ON DELETE SET NULL,
            pharmacy_id UUID REFERENCES pharmacies(id) ON DELETE SET NULL,
            request_type VARCHAR(40) NOT NULL,
            status VARCHAR(30) NOT NULL DEFAULT 'SUBMITTED',
            subject VARCHAR(255),
            details TEXT NOT NULL,
            admin_note TEXT,
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_privacy_requests_user_id ON privacy_requests (user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_privacy_requests_status ON privacy_requests (status)")

    # 9. Content Reports (Chat messages/conversations & Review replies/reviews)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS content_reports (
            id UUID PRIMARY KEY,
            reporter_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            reporter_role VARCHAR(30) NOT NULL,
            target_type VARCHAR(30) NOT NULL,
            target_id UUID NOT NULL,
            order_id UUID REFERENCES orders(id) ON DELETE SET NULL,
            reason VARCHAR(80) NOT NULL,
            explanation TEXT,
            status VARCHAR(30) NOT NULL DEFAULT 'SUBMITTED',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_content_report_reporter_target UNIQUE (reporter_user_id, target_type, target_id)
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_content_reports_reporter_user_id ON content_reports (reporter_user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_content_reports_target_id ON content_reports (target_id)")

    # 10. Platform Announcements
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS platform_announcements (
            id UUID PRIMARY KEY,
            audience VARCHAR(20) NOT NULL DEFAULT 'ALL',
            category VARCHAR(40) NOT NULL DEFAULT 'ANNOUNCEMENT',
            severity VARCHAR(20) NOT NULL DEFAULT 'INFO',
            title VARCHAR(255) NOT NULL,
            body TEXT NOT NULL,
            starts_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            ends_at TIMESTAMPTZ,
            is_active BOOLEAN NOT NULL DEFAULT TRUE,
            is_demo BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_platform_announcements_audience ON platform_announcements (audience)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_platform_announcements_is_active ON platform_announcements (is_active)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS platform_announcements")
    op.execute("DROP TABLE IF EXISTS content_reports")
    op.execute("DROP TABLE IF EXISTS privacy_requests")
    op.execute("DROP TABLE IF EXISTS customer_support_messages")
    op.execute("DROP TABLE IF EXISTS customer_support_tickets")
    op.execute("DROP TABLE IF EXISTS pharmacy_support_messages")
