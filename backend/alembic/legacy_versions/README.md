# Legacy migrations (not run)

These six revisions had three separate roots, so `alembic upgrade head` could not run.
They are kept only for reference. The active chain lives in `../versions/`:

1. `0001_baseline` — full schema from the shared models (existing databases are *stamped* at this revision after a read-only comparison).
2. `0002_notification_branch` — `notifications.pharmacy_id` (+ backfill from orders).
3. `0003_pharmacy_bank_branch_code` — `pharmacy_bank_details.branch_code`.
4. `0004_medicine_category_image` — `medicine_categories.image`.
5. `0005_customer_governance` — customer/pharmacy account lifecycle, complaint escalation, async support threads, privacy requests, content reports, and platform announcements.
