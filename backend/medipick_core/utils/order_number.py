"""
MediPick — Canonical Public Order Number Generator

Separates the internal database primary key (`orders.id` UUID v4) from the
customer-facing public reference (`orders.order_number`):

    Format:  MP-XXXXXXXXXX   (e.g. MP-7K9X2M8Q4P)
    Prefix:  "MP-"
    Payload: 10 cryptographically random Crockford Base32 characters
             (`0123456789ABCDEFGHJKMNPQRSTVWXYZ`, excluding I, L, O, U).
"""
from __future__ import annotations

import re
import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from medipick_core.models.order import Order

CROCKFORD_BASE32 = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
ORDER_NUMBER_PREFIX = "MP-"
ORDER_NUMBER_RANDOM_LEN = 10
ORDER_NUMBER_PATTERN = re.compile(r"^MP-[0-9A-HJKMNP-TV-Z]{10}$")


def generate_order_number() -> str:
    """Return a single cryptographically random public order reference `MP-XXXXXXXXXX`."""
    suffix = "".join(secrets.choice(CROCKFORD_BASE32) for _ in range(ORDER_NUMBER_RANDOM_LEN))
    return f"{ORDER_NUMBER_PREFIX}{suffix}"


async def allocate_order_number(db: AsyncSession, max_attempts: int = 10) -> str | None:
    """Generate a unique public order number, retrying if a collision is detected."""
    for _ in range(max_attempts):
        candidate = generate_order_number()
        taken = await db.execute(select(Order.id).where(Order.order_number == candidate))
        if taken.first() is None:
            return candidate
    return None
