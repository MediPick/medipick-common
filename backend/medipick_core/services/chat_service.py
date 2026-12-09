"""
MediPick Core — Order chat service (shared by both backends).

Who may use an order's chat:
  * the customer who owns the order;
  * staff rostered (active profile) at the order's branch — sending needs canReviewRx,
    Investors have no access;
  * company owners for sister branches linked by the same company_id (never by name);
  * PLATFORM_ADMIN (read access for seeded/dev oversight; there is no admin API yet).

Live delivery: writes go through REST, then the configured emitter broadcasts to the
order's Socket.IO room. Only the customer backend runs the Socket.IO server and
installs a real emitter (`set_emitter`); elsewhere the emitter is a no-op and
clients fall back to polling.
"""
from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from medipick_core import rbac, storage
from medipick_core.exceptions import MediPickException
from medipick_core.models.chat import ChatMessage, ChatSession, SenderRole
from medipick_core.models.customer import Customer
from medipick_core.models.notification import NotificationType
from medipick_core.models.order import Order, OrderState
from medipick_core.models.pharmacy import Pharmacy
from medipick_core.models.staff_profile import PharmacyStaffProfile
from medipick_core.models.user import User, UserRole
from medipick_core.schemas.chat import CHAT_HISTORY_MAX, ChatMessageOut
from medipick_core.services.notification_service import notification_service

STAFF_USER_ROLES = (UserRole.PHARMACIST, UserRole.PHARMACY_STAFF)
CLOSED_CHAT_STATES = {OrderState.CANCELLED, OrderState.CLOSED, OrderState.REJECTED}
ATTACHMENT_PURPOSES = {"chat", "prescriptions", "issues"}

Emitter = Callable[[uuid.UUID, dict], Awaitable[None]]


async def _noop_emit(_order_id: uuid.UUID, _payload: dict) -> None:
    return None


class ChatService:

    def __init__(self) -> None:
        self._emit_new_message: Emitter = _noop_emit
        self._emit_messages_read: Emitter = _noop_emit

    def set_emitter(self, new_message: Emitter, messages_read: Emitter) -> None:
        """Installed once by the process that runs the Socket.IO server."""
        self._emit_new_message = new_message
        self._emit_messages_read = messages_read

    # ── Access ────────────────────────────────────────────────────────────────

    async def _all_profiles(self, db: AsyncSession, user: User) -> list[PharmacyStaffProfile]:
        """Every staff profile of the user (one per branch), owner/home profile first."""
        if user.role not in STAFF_USER_ROLES:
            return []
        return list((await db.execute(
            select(PharmacyStaffProfile)
            .where(PharmacyStaffProfile.user_id == user.id)
            .order_by(PharmacyStaffProfile.is_owner.desc(), PharmacyStaffProfile.created_at.asc())
        )).scalars().all())

    async def staff_profile(
        self, db: AsyncSession, user: User, pharmacy_id: uuid.UUID | None = None
    ) -> PharmacyStaffProfile | None:
        """The active profile at `pharmacy_id` if rostered there, else the home profile."""
        active = [p for p in await self._all_profiles(db, user) if p.is_active]
        if not active:
            return None
        if pharmacy_id is not None:
            for p in active:
                if p.pharmacy_id == pharmacy_id:
                    return p
        return active[0]

    async def _authorize_staff(self, db: AsyncSession, user: User, order: Order) -> None:
        forbidden = MediPickException("FORBIDDEN", 403, "You can only access orders for your assigned pharmacy.")
        profiles = await self._all_profiles(db, user)
        active = [p for p in profiles if p.is_active]

        if not profiles:
            # Legacy staff account without a roster profile: own pharmacy only.
            if user.pharmacy_id is None or order.pharmacy_id != user.pharmacy_id:
                raise forbidden
            return
        if not active:
            raise MediPickException("ACCOUNT_SUSPENDED", 403, "Your access to this pharmacy has been revoked.")

        membership = next((p for p in active if p.pharmacy_id == order.pharmacy_id), None)
        if membership is not None:
            if rbac.normalize_role(membership.staff_role) == rbac.INVESTOR:
                raise MediPickException("FORBIDDEN", 403, "Investor accounts cannot access patient order chats.")
            return

        owner = next(
            (p for p in active if p.is_owner or rbac.normalize_role(p.staff_role) in rbac.OWNER_ROLES), None
        )
        if owner is not None and order.pharmacy_id is not None:
            owner_pharm = await db.get(Pharmacy, owner.pharmacy_id)
            order_pharm = await db.get(Pharmacy, order.pharmacy_id)
            if (
                owner_pharm is not None
                and order_pharm is not None
                and owner_pharm.company_id is not None
                and owner_pharm.company_id == order_pharm.company_id
            ):
                return
        raise forbidden

    async def authorized_order(
        self, db: AsyncSession, user: User, order_id: uuid.UUID
    ) -> tuple[Order, Customer | None]:
        order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
        if order is None:
            raise MediPickException("ORDER_NOT_FOUND", 404, "Order not found.")
        if user.role in STAFF_USER_ROLES:
            await self._authorize_staff(db, user, order)
            return order, None
        if user.role == UserRole.PLATFORM_ADMIN:
            return order, None
        customer = (await db.execute(select(Customer).where(Customer.user_id == user.id))).scalar_one_or_none()
        if customer is None or order.customer_id != customer.id:
            raise MediPickException("ORDER_NOT_FOUND", 404, "Order not found.")
        return order, customer

    async def can_access(self, db: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID) -> bool:
        user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if user is None or not user.is_active:
            return False
        try:
            await self.authorized_order(db, user, order_id)
        except MediPickException:
            return False
        return True

    async def can_reply(self, db: AsyncSession, user: User) -> bool:
        if user.role in (UserRole.CUSTOMER, UserRole.PLATFORM_ADMIN):
            return True
        profile = await self.staff_profile(db, user)
        if profile is None:
            return user.role == UserRole.PHARMACIST
        return rbac.normalize_role(profile.staff_role) in rbac.SLMC_ROLES

    # ── Sessions & history ────────────────────────────────────────────────────

    async def _session_for(self, db: AsyncSession, order: Order) -> ChatSession:
        # ON CONFLICT so two first messages racing each other can't create two sessions.
        await db.execute(
            insert(ChatSession)
            .values(id=uuid.uuid4(), order_id=order.id, customer_id=order.customer_id, pharmacy_id=order.pharmacy_id)
            .on_conflict_do_nothing(index_elements=["order_id"])
        )
        return (await db.execute(select(ChatSession).where(ChatSession.order_id == order.id))).scalar_one()

    async def list_messages(
        self, db: AsyncSession, user: User, order_id: uuid.UUID, limit: int = CHAT_HISTORY_MAX
    ) -> list[ChatMessageOut]:
        """The latest `limit` messages (capped), oldest first."""
        order, _ = await self.authorized_order(db, user, order_id)
        session = (await db.execute(select(ChatSession).where(ChatSession.order_id == order.id))).scalar_one_or_none()
        if session is None:
            return []
        limit = max(1, min(limit, CHAT_HISTORY_MAX))
        latest = (await db.execute(
            select(ChatMessage)
            .where(ChatMessage.chat_session_id == session.id)
            .order_by(ChatMessage.sent_at.desc(), ChatMessage.id.desc())
            .limit(limit)
        )).scalars().all()
        return [ChatMessageOut.from_message(m, order.id) for m in reversed(latest)]

    # ── Send ─────────────────────────────────────────────────────────────────

    def create_upload_url(self, user: User) -> tuple[str, str, int]:
        from medipick_core.config import get_core_settings
        file_key = storage.make_file_key("chat", user.id)
        return storage.create_upload_url(file_key), file_key, get_core_settings().UPLOAD_URL_EXPIRE_SECONDS

    async def _clean_attachment(self, user: User, attachment_url: str | None) -> str | None:
        if not attachment_url or not attachment_url.strip():
            return None
        from urllib.parse import urlparse

        from medipick_core.config import get_core_settings

        raw = attachment_url.strip()
        # Absolute URLs must point at our own storage host (no external / phishing links).
        if raw.startswith(("http://", "https://")):
            trusted_hosts = {urlparse(get_core_settings().PUBLIC_BASE_URL).hostname, "localhost", "127.0.0.1"}
            if urlparse(raw).hostname not in trusted_hosts:
                raise MediPickException(
                    "INVALID_ATTACHMENT_URL", 400, "External or untrusted attachment links are not permitted."
                )
        file_key = storage.extract_file_key(raw)
        if not file_key:
            raise MediPickException("INVALID_ATTACHMENT_URL", 400, "Attachment must be a valid uploaded file key.")
        purpose, owner_id, _ = file_key.split("/")
        if purpose not in ATTACHMENT_PURPOSES:
            raise MediPickException("INVALID_ATTACHMENT_PURPOSE", 400, "Invalid attachment type.")
        # Customers may only attach files uploaded from their own account.
        if user.role in (UserRole.CUSTOMER,) and owner_id != str(user.id):
            raise MediPickException("FORBIDDEN", 403, "You can only attach files uploaded from your account.")
        if not await storage.afile_exists(file_key):
            raise MediPickException(
                "FILE_NOT_FOUND", 400, "Uploaded attachment was not found on server. Please upload first."
            )
        return file_key

    async def send(
        self, db: AsyncSession, user: User, order_id: uuid.UUID, text: str, attachment_url: str | None = None
    ) -> ChatMessageOut:
        order, customer = await self.authorized_order(db, user, order_id)
        profile = None
        if user.role in STAFF_USER_ROLES:
            profile = await self.staff_profile(db, user, order.pharmacy_id)
            if profile is None:
                if user.role != UserRole.PHARMACIST:
                    raise MediPickException("FORBIDDEN", 403, "Your role has read-only chat access.")
            else:
                canonical = rbac.normalize_role(profile.staff_role)
                if not (canonical and rbac.permissions_for(canonical).get("canReviewRx")):
                    raise MediPickException("FORBIDDEN", 403, f"Your role ({profile.staff_role}) has read-only chat access.")
        if order.state in CLOSED_CHAT_STATES:
            raise MediPickException("CHAT_CLOSED", 409, "This order's chat is closed.")

        clean_attachment_key = await self._clean_attachment(user, attachment_url)

        role = SenderRole(user.role.value)
        if customer is not None:
            sender_name = customer.username
        elif profile is not None and profile.full_name:
            sender_name = profile.full_name
        elif role == SenderRole.PHARMACIST:
            pharmacy = await db.get(Pharmacy, order.pharmacy_id) if order.pharmacy_id else None
            sender_name = (pharmacy.pharmacist_name if pharmacy else None) or "Pharmacist"
        elif role == SenderRole.PHARMACY_STAFF:
            sender_name = "Pharmacy Staff"
        else:
            sender_name = "MediPick Support"

        session = await self._session_for(db, order)

        # Tell the customer about a pharmacy reply — once per unread streak, not per message.
        notify_customer = False
        notify_staff = False
        if role == SenderRole.CUSTOMER and order.pharmacy_id is not None:
            # Serialize customer sends so concurrent messages cannot duplicate a streak alert.
            await db.execute(
                select(ChatSession.id).where(ChatSession.id == session.id).with_for_update()
            )
            unread_from_customer = (await db.execute(
                select(ChatMessage.id).where(
                    ChatMessage.chat_session_id == session.id,
                    ChatMessage.sender_role == SenderRole.CUSTOMER,
                    ChatMessage.is_read.is_(False),
                ).limit(1)
            )).first()
            notify_staff = unread_from_customer is None
        if role != SenderRole.CUSTOMER and order.customer_id is not None:
            unread_from_pharmacy = (await db.execute(
                select(ChatMessage.id).where(
                    ChatMessage.chat_session_id == session.id,
                    ChatMessage.sender_role != SenderRole.CUSTOMER,
                    ChatMessage.is_read.is_(False),
                ).limit(1)
            )).first()
            notify_customer = unread_from_pharmacy is None

        message = ChatMessage(
            chat_session_id=session.id,
            sender_role=role,
            sender_user_id=user.id,
            sender_name=sender_name,
            message_body=text.strip(),
            attachment_url=clean_attachment_key,
        )
        db.add(message)
        await db.flush()
        if notify_staff and order.pharmacy_id is not None:
            await notification_service.notify_pharmacy_staff(
                db,
                order.pharmacy_id,
                NotificationType.CHAT_MESSAGE,
                "New patient message",
                f"New message about order {order.order_number}.",
                order_id=order.id,
            )
        if notify_customer:
            await notification_service.notify_customer(
                db,
                order.customer_id,
                NotificationType.CHAT_MESSAGE,
                f"New message about order {order.order_number}",
                "Your pharmacist sent you a message. Open the chat to reply.",
                order_id=order.id,
            )
        out = ChatMessageOut.from_message(message, order.id)

        # Commit before broadcasting so nobody receives a message that could still roll back.
        await db.commit()
        await self._emit_new_message(order.id, out.model_dump(mode="json"))
        return out

    # ── Read receipts ─────────────────────────────────────────────────────────

    async def mark_session_read(self, db: AsyncSession, session_id: uuid.UUID, *, reader_is_customer: bool) -> int:
        """Mark the other side's unread messages in one session as read. Returns the count."""
        incoming = (
            ChatMessage.sender_role != SenderRole.CUSTOMER
            if reader_is_customer
            else ChatMessage.sender_role == SenderRole.CUSTOMER
        )
        result = await db.execute(
            update(ChatMessage)
            .where(ChatMessage.chat_session_id == session_id, incoming, ChatMessage.is_read.is_(False))
            .values(is_read=True)
        )
        return result.rowcount or 0

    async def mark_read(self, db: AsyncSession, user: User, order_id: uuid.UUID) -> int:
        order, _ = await self.authorized_order(db, user, order_id)
        session = (await db.execute(select(ChatSession).where(ChatSession.order_id == order.id))).scalar_one_or_none()
        if session is None:
            return 0
        count = await self.mark_session_read(db, session.id, reader_is_customer=user.role == UserRole.CUSTOMER)
        if count > 0:
            await db.commit()
            await self._emit_messages_read(order.id, {
                "orderId": str(order.id),
                "readerRole": user.role.value,
                "markedCount": count,
            })
        return count


chat_service = ChatService()
