"""
MediPick — Shared Customer Support, Privacy Requests, Content Reports & Platform Announcements.
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from medipick_core.database import Base
from medipick_core.models._types import str_enum


class CustomerSupportCategory(str, enum.Enum):
    ACCOUNT_AND_LOGIN = "Account and Login"
    PAYMENT_AND_REFUND = "Payment and Refund"
    PRESCRIPTION_UPLOAD = "Prescription Upload"
    ORDER_PROBLEMS = "Order Problems"
    PHARMACY_SERVICE = "Pharmacy Service"
    PRIVACY_AND_DATA = "Privacy and Data Protection"
    APP_TECHNICAL = "App Technical Problems"
    OTHER = "Other"


class CustomerSupportStatus(str, enum.Enum):
    OPEN = "OPEN"
    UNDER_REVIEW = "UNDER_REVIEW"
    WAITING_FOR_CUSTOMER = "WAITING_FOR_CUSTOMER"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class CustomerSupportTicket(Base):
    __tablename__ = "customer_support_tickets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True,
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True,
    )
    ticket_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    category: Mapped[CustomerSupportCategory] = mapped_column(str_enum(CustomerSupportCategory, 60), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    attachment_keys: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    status: Mapped[CustomerSupportStatus] = mapped_column(
        str_enum(CustomerSupportStatus, 30), default=CustomerSupportStatus.OPEN, nullable=False, index=True,
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )

    messages: Mapped[list["CustomerSupportMessage"]] = relationship(
        "CustomerSupportMessage",
        back_populates="ticket",
        cascade="all, delete-orphan",
        order_by="CustomerSupportMessage.created_at",
    )


class CustomerSupportMessage(Base):
    __tablename__ = "customer_support_messages"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customer_support_tickets.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    sender_role: Mapped[str] = mapped_column(String(20), nullable=False)  # CUSTOMER | SUPPORT | SYSTEM
    sender_name: Mapped[str] = mapped_column(String(120), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    attachment_keys: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    ticket: Mapped[CustomerSupportTicket] = relationship("CustomerSupportTicket", back_populates="messages")


class PrivacyRequestType(str, enum.Enum):
    DATA_ANONYMISATION = "DATA_ANONYMISATION"
    ACCOUNT_DELETION = "ACCOUNT_DELETION"
    PRESCRIPTION_MEDIA_PURGE = "PRESCRIPTION_MEDIA_PURGE"
    PRIVACY_CONCERN = "PRIVACY_CONCERN"
    PHARMACY_CLOSURE = "PHARMACY_CLOSURE"


class PrivacyRequestStatus(str, enum.Enum):
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    ACTION_REQUIRED = "ACTION_REQUIRED"
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"


class PrivacyRequest(Base):
    __tablename__ = "privacy_requests"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    customer_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True,
    )
    pharmacy_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("pharmacies.id", ondelete="SET NULL"), nullable=True, index=True,
    )
    request_type: Mapped[PrivacyRequestType] = mapped_column(str_enum(PrivacyRequestType, 40), nullable=False)
    status: Mapped[PrivacyRequestStatus] = mapped_column(
        str_enum(PrivacyRequestStatus, 30), default=PrivacyRequestStatus.SUBMITTED, nullable=False, index=True,
    )
    subject: Mapped[str | None] = mapped_column(String(255), nullable=True)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )


class ReportTargetType(str, enum.Enum):
    CHAT_MESSAGE = "CHAT_MESSAGE"
    CHAT_CONVERSATION = "CHAT_CONVERSATION"
    REVIEW_REPLY = "REVIEW_REPLY"
    CUSTOMER_REVIEW = "CUSTOMER_REVIEW"


class ContentReportStatus(str, enum.Enum):
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    ACTIONED = "ACTIONED"
    DISMISSED = "DISMISSED"


class ContentReport(Base):
    __tablename__ = "content_reports"
    __table_args__ = (
        UniqueConstraint("reporter_user_id", "target_type", "target_id", name="uq_content_report_reporter_target"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reporter_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    reporter_role: Mapped[str] = mapped_column(String(30), nullable=False)
    target_type: Mapped[ReportTargetType] = mapped_column(str_enum(ReportTargetType, 30), nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True,
    )
    reason: Mapped[str] = mapped_column(String(80), nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[ContentReportStatus] = mapped_column(
        str_enum(ContentReportStatus, 30), default=ContentReportStatus.SUBMITTED, nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )


class PlatformAnnouncement(Base):
    __tablename__ = "platform_announcements"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    audience: Mapped[str] = mapped_column(String(20), default="ALL", nullable=False, index=True)  # ALL | CUSTOMER | PHARMACY
    category: Mapped[str] = mapped_column(String(40), default="ANNOUNCEMENT", nullable=False)  # MAINTENANCE | SERVICE_INTERRUPTION | POLICY_UPDATE | ANNOUNCEMENT
    severity: Mapped[str] = mapped_column(String(20), default="INFO", nullable=False)  # INFO | WARNING | CRITICAL
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
