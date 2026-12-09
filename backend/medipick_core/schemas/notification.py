"""MediPick Core — Shared Notification Pydantic Schemas."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from medipick_core.models.notification import Notification, NotificationType
from medipick_core.services.notification_service import get_notification_rule


class NotificationOut(BaseModel):
    """Canonical customer/base notification response DTO."""

    id: str
    type: NotificationType
    title: str
    body: str
    orderId: str | None
    targetType: str | None = None
    targetId: str | None = None
    read: bool
    createdAt: datetime

    @staticmethod
    def from_notification(n: Notification) -> "NotificationOut":
        return NotificationOut(
            id=str(n.id),
            type=n.notification_type,
            title=n.title,
            body=n.message_body,
            orderId=str(n.order_id) if n.order_id else None,
            targetType=n.target_type,
            targetId=str(n.target_id) if n.target_id else None,
            read=n.is_read,
            createdAt=n.created_at,
        )


class PharmacyNotificationOut(NotificationOut):
    """Role-filtered staff notification with UI deep-link routing metadata (Pharmacy & Admin)."""

    category: str
    prescriptionId: str | None
    targetTab: str
    targetSubTab: str | None

    @staticmethod
    def from_notification(n: Notification) -> "PharmacyNotificationOut":
        rule = get_notification_rule(n.notification_type)
        return PharmacyNotificationOut(
            id=str(n.id),
            type=n.notification_type,
            category=rule.category,
            title=n.title,
            body=n.message_body,
            orderId=str(n.order_id) if n.order_id else None,
            prescriptionId=str(n.prescription_id) if n.prescription_id else None,
            targetType=n.target_type,
            targetId=str(n.target_id) if n.target_id else None,
            targetTab=rule.target_tab,
            targetSubTab=rule.target_subtab,
            read=n.is_read,
            createdAt=n.created_at,
        )


class UnreadCountResponse(BaseModel):
    unreadCount: int


class MarkReadBody(BaseModel):
    read: bool = True


class MarkReadResponse(BaseModel):
    id: str
    read: bool


class MarkAllReadResponse(BaseModel):
    markedCount: int
