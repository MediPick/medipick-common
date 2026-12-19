"""
MediPick — Shared Role-Based Notification Service (Customer, Pharmacy & Admin).

Stores persistent per-user notifications in PostgreSQL (`notifications` table),
enforces role-based fan-out and defense-in-depth visibility across dispensary staff
roles (`medipick_core.rbac`), delivers mobile push alerts via Expo for customers,
and provides deep-link routing metadata for the Pharmacy Command Center and future
Admin Console.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import logging
from medipick_core.config import get_core_settings
from typing import Iterable
import uuid

import httpx
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from medipick_core import rbac
from medipick_core.exceptions import MediPickException
from medipick_core.models.customer import Customer
from medipick_core.models.notification import Notification, NotificationType
from medipick_core.models.staff_profile import PharmacyStaffProfile
from medipick_core.models.user import User, UserRole

logger = logging.getLogger(__name__)

_EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
_background_pushes: set[asyncio.Task] = set()


@dataclass(frozen=True)
class NotificationRouteRule:
    required_permissions: tuple[str, ...]
    allowed_roles: tuple[str, ...]
    target_tab: str
    target_subtab: str | None
    category: str


# Canonical role-based visibility and UI routing per notification type.
# A staff member sees a notification when their canonical role grants AT LEAST ONE
# permission in `required_permissions` OR matches `allowed_roles`.
NOTIFICATION_RULES: dict[NotificationType, NotificationRouteRule] = {
    NotificationType.NEW_ORDER_RECEIVED: NotificationRouteRule(
        required_permissions=("canReviewRx", "canApproveQuotes", "canManageInventory"),
        allowed_roles=(),
        target_tab="orders",
        target_subtab="Quotes",
        category="orders",
    ),
    NotificationType.QUOTE_ACCEPTED: NotificationRouteRule(
        required_permissions=("canReviewRx", "canManageInventory"),
        allowed_roles=(),
        target_tab="orders",
        target_subtab="Packing",
        category="orders",
    ),
    NotificationType.QUOTE_DECLINED: NotificationRouteRule(
        required_permissions=("canReviewRx", "canApproveQuotes"),
        allowed_roles=(),
        target_tab="orders",
        target_subtab="Quotes",
        category="orders",
    ),
    NotificationType.PICKUP_READY: NotificationRouteRule(
        required_permissions=("canManageInventory", "canReviewRx"),
        allowed_roles=(rbac.CASHIER,),
        target_tab="orders",
        target_subtab="Ready",
        category="orders",
    ),
    NotificationType.PICKUP_EXTENSION_REQUEST: NotificationRouteRule(
        required_permissions=("canReviewRx", "canApproveQuotes", "canManageInventory"),
        allowed_roles=(),
        target_tab="orders",
        target_subtab="Ready",
        category="orders",
    ),
    NotificationType.ORDER_CANCELLED: NotificationRouteRule(
        required_permissions=("canReviewRx", "canManageInventory"),
        allowed_roles=(rbac.CASHIER,),
        target_tab="orders",
        target_subtab="Cancelled",
        category="orders",
    ),
    NotificationType.LOW_STOCK_ALERT: NotificationRouteRule(
        required_permissions=("canManageInventory",),
        allowed_roles=(),
        target_tab="inventory",
        target_subtab=None,
        category="inventory",
    ),
    NotificationType.PRODUCT_REQUEST_UPDATE: NotificationRouteRule(
        required_permissions=("canManageInventory",),
        allowed_roles=(),
        target_tab="inventory",
        target_subtab=None,
        category="inventory",
    ),
    NotificationType.ISSUE_REPORTED: NotificationRouteRule(
        required_permissions=("canProcessRefunds", "canManageStaff"),
        allowed_roles=(),
        target_tab="patients",
        target_subtab="disputes",
        category="patients",
    ),
    NotificationType.ISSUE_RESOLVED: NotificationRouteRule(
        required_permissions=("canProcessRefunds", "canManageStaff"),
        allowed_roles=(),
        target_tab="patients",
        target_subtab="disputes",
        category="patients",
    ),
    NotificationType.COMPLIANCE_ALERT: NotificationRouteRule(
        required_permissions=("canManageStaff",),
        allowed_roles=(),
        target_tab="compliance",
        target_subtab=None,
        category="compliance",
    ),
    NotificationType.PAYMENT_SETTLEMENT: NotificationRouteRule(
        required_permissions=("canViewFinancials",),
        allowed_roles=(),
        target_tab="stats",
        target_subtab=None,
        category="financials",
    ),
    NotificationType.PAYMENT_CONFIRMED: NotificationRouteRule(
        required_permissions=("canViewFinancials", "canReviewRx"),
        allowed_roles=(rbac.CASHIER,),
        target_tab="orders",
        target_subtab="Packing",
        category="financials",
    ),
    NotificationType.PAYMENT_SUCCESSFUL: NotificationRouteRule(
        required_permissions=("canViewFinancials", "canReviewRx"),
        allowed_roles=(rbac.CASHIER,),
        target_tab="orders",
        target_subtab="Packing",
        category="financials",
    ),
    NotificationType.ORDER_STATUS_CHANGED: NotificationRouteRule(
        required_permissions=("canReviewRx", "canManageStaff", "canManageInventory"),
        allowed_roles=(rbac.CASHIER,),
        target_tab="orders",
        target_subtab=None,
        category="orders",
    ),
    NotificationType.PRESCRIPTION_APPROVED: NotificationRouteRule(
        required_permissions=("canReviewRx",),
        allowed_roles=(),
        target_tab="orders",
        target_subtab="Quotes",
        category="orders",
    ),
    NotificationType.PRESCRIPTION_REJECTED: NotificationRouteRule(
        required_permissions=("canReviewRx",),
        allowed_roles=(),
        target_tab="orders",
        target_subtab="Quotes",
        category="orders",
    ),
    # Customer-only type: no staff role ever sees it (empty permission set).
    NotificationType.QUOTE_RECEIVED: NotificationRouteRule(
        required_permissions=(),
        allowed_roles=(),
        target_tab="orders",
        target_subtab="Quotes",
        category="orders",
    ),
    NotificationType.CHAT_MESSAGE: NotificationRouteRule(
        required_permissions=("canReviewRx",),
        allowed_roles=(),
        target_tab="patients",
        target_subtab="messages",
        category="patients",
    ),
    NotificationType.REVIEW_RECEIVED: NotificationRouteRule(
        required_permissions=("canReviewRx", "canManageStaff"),
        allowed_roles=(),
        target_tab="patients",
        target_subtab="reviews",
        category="patients",
    ),
    NotificationType.SYSTEM: NotificationRouteRule(
        required_permissions=(
            "canManageStaff", "canReviewRx", "canManageInventory",
            "canApproveQuotes", "canProcessRefunds", "canViewFinancials",
        ),
        allowed_roles=("CASHIER", "DISPENSARY_ASSISTANT", "INVENTORY_CLERK", "INVESTOR"),
        target_tab="dashboard",
        target_subtab=None,
        category="system",
    ),
    NotificationType.PLATFORM_ANNOUNCEMENT: NotificationRouteRule(
        required_permissions=(
            "canManageStaff", "canReviewRx", "canManageInventory",
            "canApproveQuotes", "canProcessRefunds", "canViewFinancials",
        ),
        allowed_roles=("CASHIER", "DISPENSARY_ASSISTANT", "INVENTORY_CLERK", "INVESTOR"),
        target_tab="dashboard",
        target_subtab=None,
        category="system",
    ),
    NotificationType.ISSUE_UPDATED: NotificationRouteRule(
        required_permissions=("canProcessRefunds", "canManageStaff"),
        allowed_roles=(),
        target_tab="patients",
        target_subtab="disputes",
        category="patients",
    ),
    NotificationType.REVIEW_REPLIED: NotificationRouteRule(
        required_permissions=(),
        allowed_roles=(),
        target_tab="patients",
        target_subtab="reviews",
        category="patients",
    ),
    NotificationType.ACCOUNT_ALERT: NotificationRouteRule(
        required_permissions=(),
        allowed_roles=(),
        target_tab="settings",
        target_subtab=None,
        category="system",
    ),
    NotificationType.PRIVACY_REQUEST_UPDATE: NotificationRouteRule(
        required_permissions=(),
        allowed_roles=(),
        target_tab="settings",
        target_subtab=None,
        category="system",
    ),
    NotificationType.SUPPORT_TICKET_UPDATE: NotificationRouteRule(
        required_permissions=("canManageStaff",),
        allowed_roles=(),
        target_tab="support",
        target_subtab=None,
        category="system",
    ),
}

_DEFAULT_RULE = NotificationRouteRule(
    required_permissions=("canManageStaff", "canReviewRx"),
    allowed_roles=(),
    target_tab="dashboard",
    target_subtab=None,
    category="system",
)


def get_notification_rule(notification_type: NotificationType) -> NotificationRouteRule:
    return NOTIFICATION_RULES.get(notification_type, _DEFAULT_RULE)


def staff_matches_target(
    staff_role: str | None,
    required_permissions: Iterable[str],
    allowed_roles: Iterable[str] = (),
) -> bool:
    canonical = rbac.normalize_role(staff_role)
    if not canonical:
        return False
    if canonical in set(allowed_roles):
        return True
    perms = rbac.permissions_for(canonical)
    return any(perms.get(p, False) for p in required_permissions)


def allowed_types_for_staff(staff_role: str | None) -> tuple[NotificationType, ...]:
    return tuple(
        ntype
        for ntype in NotificationType
        if staff_matches_target(
            staff_role,
            get_notification_rule(ntype).required_permissions,
            get_notification_rule(ntype).allowed_roles,
        )
    )


async def _send_expo_push(token: str, title: str, body: str, data: dict) -> None:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                _EXPO_PUSH_URL,
                json={"to": token, "title": title, "body": body, "data": data, "sound": "default"},
            )
            if resp.status_code >= 400:
                logger.warning("Expo push rejected (%s): %s", resp.status_code, resp.text[:200])
    except Exception:
        logger.warning("Expo push failed", exc_info=True)


class NotificationService:

    async def notify_customer(
        self,
        db: AsyncSession,
        customer_id: uuid.UUID,
        notification_type: NotificationType,
        title: str,
        body: str,
        order_id: uuid.UUID | None = None,
        prescription_id: uuid.UUID | None = None,
        target_type: str | None = None,
        target_id: uuid.UUID | None = None,
    ) -> Notification | None:
        result = await db.execute(select(Customer).where(Customer.id == customer_id))
        customer = result.scalar_one_or_none()
        if customer is None:
            return None

        notification = Notification(
            user_id=customer.user_id,
            order_id=order_id,
            prescription_id=prescription_id,
            target_type=target_type,
            target_id=target_id,
            notification_type=notification_type,
            title=title[:255],
            message_body=body,
        )
        db.add(notification)
        await db.flush()

        expo_push_enabled = get_core_settings().EXPO_PUSH_ENABLED
        if expo_push_enabled and customer.push_notifications_enabled and customer.push_token:
            data = {"type": notification_type.value, "notificationId": str(notification.id)}
            if order_id:
                data["orderId"] = str(order_id)
            task = asyncio.create_task(_send_expo_push(customer.push_token, title, body, data))
            _background_pushes.add(task)
            task.add_done_callback(_background_pushes.discard)

        return notification

    async def notify_pharmacy_staff(
        self,
        db: AsyncSession,
        pharmacy_id: uuid.UUID,
        notification_type: NotificationType,
        title: str,
        body: str,
        *,
        order_id: uuid.UUID | None = None,
        prescription_id: uuid.UUID | None = None,
        target_type: str | None = None,
        target_id: uuid.UUID | None = None,
        required_permissions: Iterable[str] | None = None,
        allowed_roles: Iterable[str] | None = None,
        exclude_user_id: uuid.UUID | None = None,
    ) -> list[Notification]:
        """Fan out a role-filtered notification to active staff in `pharmacy_id`."""
        rule = get_notification_rule(notification_type)
        perms = tuple(required_permissions) if required_permissions is not None else rule.required_permissions
        roles = tuple(allowed_roles) if allowed_roles is not None else rule.allowed_roles

        staff_rows = (await db.execute(
            select(PharmacyStaffProfile.user_id, PharmacyStaffProfile.staff_role)
            .join(User, User.id == PharmacyStaffProfile.user_id)
            .where(
                PharmacyStaffProfile.pharmacy_id == pharmacy_id,
                PharmacyStaffProfile.is_active.is_(True),
                User.is_active.is_(True),
            )
        )).all()

        seen_users: set[uuid.UUID] = set()
        created: list[Notification] = []
        for user_id, staff_role in staff_rows:
            if user_id in seen_users or (exclude_user_id is not None and user_id == exclude_user_id):
                continue
            if not staff_matches_target(staff_role, perms, roles):
                continue
            seen_users.add(user_id)
            n = Notification(
                user_id=user_id,
                order_id=order_id,
                prescription_id=prescription_id,
                pharmacy_id=pharmacy_id,
                target_type=target_type,
                target_id=target_id,
                notification_type=notification_type,
                title=title[:255],
                message_body=body,
            )
            db.add(n)
            created.append(n)

        if created:
            await db.flush()
        return created

    async def notify_admin(
        self,
        db: AsyncSession,
        notification_type: NotificationType,
        title: str,
        body: str,
        *,
        order_id: uuid.UUID | None = None,
        prescription_id: uuid.UUID | None = None,
        target_type: str | None = None,
        target_id: uuid.UUID | None = None,
    ) -> list[Notification]:
        """Fan out a governance/compliance alert to active PLATFORM_ADMIN accounts."""
        admin_ids = (await db.execute(
            select(User.id).where(User.role == UserRole.PLATFORM_ADMIN, User.is_active.is_(True))
        )).scalars().all()
        created: list[Notification] = []
        for admin_id in admin_ids:
            n = Notification(
                user_id=admin_id,
                order_id=order_id,
                prescription_id=prescription_id,
                notification_type=notification_type,
                title=title[:255],
                message_body=body,
            )
            db.add(n)
            created.append(n)
        if created:
            await db.flush()
        return created

    @staticmethod
    def _base_conditions(
        user_id: uuid.UUID,
        *,
        unread_only: bool = False,
        allowed_types: Iterable[NotificationType] | None = None,
        pharmacy_id: uuid.UUID | None = None,
    ) -> list:
        conditions = [Notification.user_id == user_id]
        if pharmacy_id is not None:
            # Current branch only; rows without a branch (legacy / system) stay visible.
            conditions.append(or_(Notification.pharmacy_id == pharmacy_id, Notification.pharmacy_id.is_(None)))
        if unread_only:
            conditions.append(Notification.is_read.is_(False))
        if allowed_types is not None:
            types_tuple = tuple(allowed_types)
            if not types_tuple:
                # Impossible condition yields an empty set cleanly.
                conditions.append(Notification.user_id.is_(None))
            else:
                conditions.append(Notification.notification_type.in_(types_tuple))
        return conditions

    async def list_notifications(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        unread_only: bool,
        page: int,
        limit: int,
        *,
        allowed_types: Iterable[NotificationType] | None = None,
        pharmacy_id: uuid.UUID | None = None,
    ) -> tuple[list[Notification], int]:
        conditions = self._base_conditions(
            user_id, unread_only=unread_only, allowed_types=allowed_types, pharmacy_id=pharmacy_id
        )
        total = (await db.execute(select(func.count()).select_from(Notification).where(*conditions))).scalar_one()
        result = await db.execute(
            select(Notification)
            .where(*conditions)
            .order_by(Notification.created_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
        return list(result.scalars().all()), total

    async def list_for_staff(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        staff_role: str | None,
        unread_only: bool,
        page: int,
        limit: int,
        *,
        pharmacy_id: uuid.UUID | None = None,
    ) -> tuple[list[Notification], int]:
        return await self.list_notifications(
            db, user_id, unread_only, page, limit,
            allowed_types=allowed_types_for_staff(staff_role), pharmacy_id=pharmacy_id,
        )

    async def set_read(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        notification_id: uuid.UUID,
        is_read: bool = True,
        *,
        allowed_types: Iterable[NotificationType] | None = None,
        pharmacy_id: uuid.UUID | None = None,
    ) -> Notification:
        conditions = self._base_conditions(user_id, allowed_types=allowed_types, pharmacy_id=pharmacy_id)
        conditions.append(Notification.id == notification_id)
        result = await db.execute(select(Notification).where(*conditions))
        notification = result.scalar_one_or_none()
        if notification is None:
            raise MediPickException("NOT_FOUND", 404, "Notification not found.")

        notification.is_read = is_read
        await db.flush()
        return notification

    async def mark_read(
        self, db: AsyncSession, user_id: uuid.UUID, notification_id: uuid.UUID
    ) -> Notification:
        return await self.set_read(db, user_id, notification_id, True)

    async def mark_all_read(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        *,
        allowed_types: Iterable[NotificationType] | None = None,
        pharmacy_id: uuid.UUID | None = None,
    ) -> int:
        conditions = self._base_conditions(
            user_id, unread_only=True, allowed_types=allowed_types, pharmacy_id=pharmacy_id
        )
        result = await db.execute(
            update(Notification).where(*conditions).values(is_read=True)
        )
        await db.flush()
        return result.rowcount

    async def clear_read(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        *,
        allowed_types: Iterable[NotificationType] | None = None,
        pharmacy_id: uuid.UUID | None = None,
    ) -> int:
        """Delete already-read notifications for this user (and branch/role scope)."""
        conditions = self._base_conditions(
            user_id, unread_only=False, allowed_types=allowed_types, pharmacy_id=pharmacy_id
        )
        conditions.append(Notification.is_read.is_(True))
        result = await db.execute(delete(Notification).where(*conditions))
        await db.flush()
        return int(result.rowcount or 0)

    async def unread_count(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        *,
        allowed_types: Iterable[NotificationType] | None = None,
        pharmacy_id: uuid.UUID | None = None,
    ) -> int:
        conditions = self._base_conditions(
            user_id, unread_only=True, allowed_types=allowed_types, pharmacy_id=pharmacy_id
        )
        result = await db.execute(
            select(func.count()).select_from(Notification).where(*conditions)
        )
        return result.scalar_one()


notification_service = NotificationService()
