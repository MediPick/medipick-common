"""Baseline: the full MediPick schema from the shared models.

Fresh database  → `alembic upgrade head` creates every table.
Existing database (built earlier by create_all) → compare first
(`alembic check` / autogenerate dry run), then `alembic stamp 0001_baseline`
and `alembic upgrade head`. Never drop data to get onto this chain.

Revision ID: 0001_baseline
Revises:
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

import medipick_core.models  # noqa: F401  (registers every table)
from medipick_core.database import Base

revision: str = "0001_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    raise NotImplementedError("The baseline cannot be downgraded (it would drop every table).")
