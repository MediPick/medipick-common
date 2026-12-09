"""
MediPick — Stock Service
Reserves pharmacy inventory when an order is placed and gives it back when the
order is cancelled. Inventory rows are locked (SELECT ... FOR UPDATE) so two
customers ordering the last unit at the same moment can't both get it.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from medipick_core.utils.timeutil import LOCAL_TZ, utcnow
from medipick_core.models.inventory_item import InventoryItem
from medipick_core.models.medicine import Medicine
from medipick_core.models.notification import NotificationType
from medipick_core.models.order import OrderItem
from medipick_core.models.pharmacy_ext import InventoryItemMeta
from medipick_core.services.notification_service import notification_service


class StockService:

    async def lock_inventory(
        self, db: AsyncSession, pharmacy_id: uuid.UUID, medicine_id: uuid.UUID
    ) -> InventoryItem | None:
        result = await db.execute(
            select(InventoryItem)
            .where(InventoryItem.pharmacy_id == pharmacy_id, InventoryItem.medicine_id == medicine_id)
            .with_for_update()
        )
        return result.scalar_one_or_none()

    async def is_item_available(self, db: AsyncSession, inventory: InventoryItem) -> bool:
        today_local = utcnow().astimezone(LOCAL_TZ).date()
        if inventory.expiry_date is not None and inventory.expiry_date < today_local:
            return False
        try:
            avail = (await db.execute(
                select(InventoryItemMeta.is_available).where(
                    InventoryItemMeta.inventory_item_id == inventory.id
                )
            )).scalar_one_or_none()
            if avail is False:
                return False
        except SQLAlchemyError:
            pass
        return True

    async def try_reserve(
        self, db: AsyncSession, pharmacy_id: uuid.UUID, item: OrderItem
    ) -> bool:
        """Best-effort reservation for an item whose price is already decided
        (e.g. from a pharmacist's quote). Never fails — just doesn't reserve."""
        if item.medicine_id is None:
            return False
        inventory = await self.lock_inventory(db, pharmacy_id, item.medicine_id)
        if inventory is None or inventory.stock_quantity < item.quantity:
            return False
        if not await self.is_item_available(db, inventory):
            return False

        inventory.stock_quantity -= item.quantity
        item.inventory_item_id = inventory.id
        try:
            threshold = (await db.execute(
                select(InventoryItemMeta.min_alert_threshold).where(
                    InventoryItemMeta.inventory_item_id == inventory.id
                )
            )).scalar_one_or_none() or 20
            if inventory.stock_quantity <= threshold:
                med_name = (await db.execute(
                    select(Medicine.name).where(Medicine.id == item.medicine_id)
                )).scalar_one_or_none() or item.medicine_name
                await notification_service.notify_pharmacy_staff(
                    db,
                    pharmacy_id,
                    NotificationType.LOW_STOCK_ALERT,
                    f"Low stock: {med_name}" if inventory.stock_quantity > 0 else f"Out of stock: {med_name}",
                    (
                        f"{med_name} hit 0 units after order allocation and is paused from ordering."
                        if inventory.stock_quantity == 0
                        else f"{med_name} has {inventory.stock_quantity} units left (threshold: {threshold})."
                    ),
                )
        except SQLAlchemyError:
            pass
        return True

    async def release(
        self, db: AsyncSession, pharmacy_id: uuid.UUID, item: OrderItem
    ) -> None:
        """Restores inventory when an order is cancelled or rejected."""
        if item.inventory_item_id is None or item.medicine_id is None:
            return
        inventory = await self.lock_inventory(db, pharmacy_id, item.medicine_id)
        if inventory is not None:
            inventory.stock_quantity += item.quantity


stock_service = StockService()
