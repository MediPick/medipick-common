"""
MediPick — Order State Machine (Domain Service)
Every order state change goes through `transition()` so its side effects are
applied consistently across the entire platform.
"""
from __future__ import annotations

from medipick_core.config import get_core_settings
import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from medipick_core import rbac
from medipick_core.exceptions import MediPickException
from medipick_core.models.customer import Customer
from medipick_core.models.notification import NotificationType
from medipick_core.models.order import Order, OrderState, PaymentMethod
from medipick_core.models.quote import Quote, QuoteStatus
from medipick_core.models.user import AccountStatus, User
from medipick_core.security import generate_otp
from medipick_core.services.notification_service import notification_service
from medipick_core.services.payment_service import payment_service
from medipick_core.services.stock_service import stock_service
from medipick_core.utils.timeutil import as_aware, utcnow

FREE_CANCEL_STATES = {
    OrderState.DRAFT,
    OrderState.SUBMITTED,
    OrderState.PRESCRIPTION_VALIDATION,
    OrderState.AWAITING_PRESCRIPTION_UPLOAD,
    OrderState.REUPLOAD_REQUESTED,
    OrderState.WAITING_PHARMACY_CONFIRMATION,
}
TERMINAL_STATES = {OrderState.COMPLETED, OrderState.CANCELLED, OrderState.CLOSED, OrderState.REJECTED}

# Every legal move. order_fsm.transition() rejects anything else with 409 INVALID_TRANSITION.
_PRE_QUOTE = {
    OrderState.DRAFT,
    OrderState.SUBMITTED,
    OrderState.PRESCRIPTION_VALIDATION,
    OrderState.AWAITING_PRESCRIPTION_UPLOAD,
    OrderState.REUPLOAD_REQUESTED,
}
ALLOWED_TRANSITIONS: dict[OrderState, frozenset[OrderState]] = {
    **{
        s: frozenset({
            OrderState.SUBMITTED,
            OrderState.PRESCRIPTION_VALIDATION,
            OrderState.AWAITING_PRESCRIPTION_UPLOAD,
            OrderState.REUPLOAD_REQUESTED,
            OrderState.WAITING_PHARMACY_CONFIRMATION,
            OrderState.WAITING_CUSTOMER_CONFIRMATION,
            OrderState.CANCELLED,
            OrderState.REJECTED,
        } - {s})
        for s in _PRE_QUOTE
    },
    OrderState.WAITING_PHARMACY_CONFIRMATION: frozenset({
        OrderState.WAITING_CUSTOMER_CONFIRMATION,
        OrderState.AWAITING_PRESCRIPTION_UPLOAD,
        OrderState.REUPLOAD_REQUESTED,
        OrderState.PREPARING,
        OrderState.CANCELLED,
        OrderState.REJECTED,
    }),
    OrderState.WAITING_CUSTOMER_CONFIRMATION: frozenset({
        OrderState.PREPARING,
        OrderState.WAITING_PHARMACY_CONFIRMATION,  # quote declined → back to the pharmacy
        OrderState.AWAITING_PRESCRIPTION_UPLOAD,
        OrderState.CANCELLED,
        OrderState.REJECTED,
    }),
    OrderState.PREPARING: frozenset({OrderState.READY_FOR_PICKUP, OrderState.CANCELLED}),
    OrderState.READY_FOR_PICKUP: frozenset({OrderState.COMPLETED, OrderState.CANCELLED, OrderState.CLOSED}),
    OrderState.COMPLETED: frozenset({OrderState.ISSUE_REPORTED, OrderState.CLOSED}),
    OrderState.ISSUE_REPORTED: frozenset({OrderState.UNDER_REVIEW, OrderState.RESOLVED, OrderState.CLOSED}),
    OrderState.UNDER_REVIEW: frozenset({OrderState.RESOLVED, OrderState.CLOSED}),
    OrderState.RESOLVED: frozenset({OrderState.CLOSED}),
    OrderState.CANCELLED: frozenset(),
    OrderState.CLOSED: frozenset(),
    OrderState.REJECTED: frozenset(),
}


def can_transition(current: OrderState, new_state: OrderState) -> bool:
    return new_state in ALLOWED_TRANSITIONS.get(current, frozenset())


_NOTIFICATIONS: dict[OrderState, tuple[NotificationType, str, str]] = {
    OrderState.WAITING_PHARMACY_CONFIRMATION: (
        NotificationType.ORDER_STATUS_CHANGED, "Sent to pharmacy",
        "Order {no} is with {pharmacy} for review.",
    ),
    OrderState.WAITING_CUSTOMER_CONFIRMATION: (
        NotificationType.QUOTE_RECEIVED, "Quote received",
        "{pharmacy} sent a price quote for order {no}. Review it before it expires.",
    ),
    OrderState.AWAITING_PRESCRIPTION_UPLOAD: (
        NotificationType.PRESCRIPTION_REJECTED, "Please re-upload your prescription",
        "The prescription for order {no} wasn't clear enough to read. Upload a sharper photo.",
    ),
    OrderState.PREPARING: (
        NotificationType.ORDER_STATUS_CHANGED, "Order is being prepared",
        "{pharmacy} is preparing order {no}.",
    ),
    OrderState.READY_FOR_PICKUP: (
        NotificationType.PICKUP_READY, "Ready for pickup",
        "Order {no} is ready at {pharmacy}. Show your pickup code at the counter.",
    ),
    OrderState.COMPLETED: (
        NotificationType.ORDER_STATUS_CHANGED, "Order completed",
        "Thanks for picking up order {no}! Tap to rate your experience.",
    ),
    OrderState.CANCELLED: (
        NotificationType.ORDER_CANCELLED, "Order cancelled",
        "Order {no} was cancelled.",
    ),
}


class OrderFSM:

    async def transition(
        self,
        db: AsyncSession,
        order: Order,
        new_state: OrderState,
        *,
        reason: str | None = None,
        notify: bool = True,
    ) -> None:
        if order.state == new_state:
            return
        refunded_now = 0.0
        if not can_transition(order.state, new_state):
            raise MediPickException(
                "INVALID_TRANSITION", 409,
                f"An order in state {order.state.value} cannot move to {new_state.value}.",
            )
        now = utcnow()

        ready_while_closed_next_open: str | None = None
        if new_state == OrderState.READY_FOR_PICKUP:
            from medipick_core.models.pharmacy_ext import RoPharmacySettings
            from medipick_core.services.business_hours import add_business_minutes, schedule_status

            pickup_hours = get_core_settings().PICKUP_WINDOW_HOURS
            cfg = (await db.execute(
                select(RoPharmacySettings).where(RoPharmacySettings.pharmacy_id == order.pharmacy_id)
            )).scalar_one_or_none()
            wh = cfg.weekly_hours if cfg else None
            hols = cfg.holidays if cfg else None
            sched = schedule_status(now, weekly_hours=wh, holidays=hols)
            if not sched["is_within_hours"]:
                ready_while_closed_next_open = sched["next_open_label"] or "next opening"
            order.pickup_code = generate_otp()
            order.pickup_code_verified = False
            # Use open working hours (24 open hours ≈ 2 business days) so closed nights,
            # Sundays, and branch holidays never eat into the customer's pickup window.
            open_pickup_hours = min(int(pickup_hours), 24)
            order.pickup_deadline = add_business_minutes(
                now,
                open_pickup_hours * 60,
                weekly_hours=wh,
                holidays=hols,
            )
            order.pickup_extension_requested = False
            order.pickup_extension_status = None
            order.pickup_failed_attempts = 0
            order.pickup_locked_until = None
            if order.ready_at is None:
                order.ready_at = now

        elif new_state == OrderState.COMPLETED:
            order.completed_at = now
            order.pickup_code_verified = True
            if order.payment_method != PaymentMethod.ONLINE:
                order.is_paid = True  # settled at the counter
            if db is not None and getattr(order, "customer_id", None) is not None:
                await self.record_completed_pickup(db, order.customer_id)

        elif new_state == OrderState.CANCELLED:
            if hasattr(order, "items") and order.items:
                for it in order.items:
                    await stock_service.release(db, order.pharmacy_id, it)
            await db.execute(
                update(Quote)
                .where(Quote.order_id == order.id, Quote.status == QuoteStatus.PENDING)
                .values(status=QuoteStatus.EXPIRED)
            )
            if order.is_paid:
                # Mentioned in the cancellation message below — no separate refund notification.
                refunded_now = await payment_service.refund_order(db, order, notify=False)
            if reason:
                order.reject_reason = reason

        order.state = new_state
        await db.flush()
        if db is not None and hasattr(order, "__table__"):
            await db.refresh(order, attribute_names=["updated_at"])

        if notify and new_state in _NOTIFICATIONS:
            ntype, title, body = _NOTIFICATIONS[new_state]
            pharmacy_name = order.pharmacy.name if hasattr(order, "pharmacy") and order.pharmacy else "Pharmacy"
            if new_state == OrderState.READY_FOR_PICKUP and ready_while_closed_next_open:
                title = "Packed & ready when pharmacy opens"
                text = (
                    f"Order {order.order_number} is packed at {pharmacy_name} and will be ready for pickup "
                    f"when they open ({ready_while_closed_next_open}). Your pickup window starts at opening."
                )
            else:
                text = body.format(no=order.order_number, pharmacy=pharmacy_name)
            if new_state == OrderState.CANCELLED and reason:
                text = f"{text} Reason: {reason}"
            if new_state == OrderState.CANCELLED and refunded_now > 0:
                where = "to your card" if order.payment_method == PaymentMethod.ONLINE else "at the pharmacy counter"
                text = f"{text} A refund of LKR {refunded_now:,.2f} was issued {where}."
            await notification_service.notify_customer(
                db, order.customer_id, ntype, title, text, order_id=order.id,
            )

        pharmacy_id = getattr(order, "pharmacy_id", None)
        if notify and pharmacy_id is not None:
            order_no = getattr(order, "order_number", str(order.id))
            if new_state == OrderState.READY_FOR_PICKUP:
                await notification_service.notify_pharmacy_staff(
                    db,
                    pharmacy_id,
                    NotificationType.PICKUP_READY,
                    f"Order {order_no} ready for counter",
                    "Packaged and ready for customer pickup PIN verification.",
                    order_id=order.id,
                    required_permissions=(),
                    allowed_roles=(rbac.CASHIER,),
                )
            elif new_state == OrderState.CANCELLED:
                reason_suffix = f" ({reason})" if reason else ""
                await notification_service.notify_pharmacy_staff(
                    db,
                    pharmacy_id,
                    NotificationType.ORDER_CANCELLED,
                    f"Order {order_no} cancelled",
                    f"Order was cancelled{reason_suffix}. Reserved stock was released.",
                    order_id=order.id,
                )

    async def cancel_by_customer(self, db: AsyncSession, order: Order, customer: Customer) -> int:
        if order.state in TERMINAL_STATES or order.state not in (
            FREE_CANCEL_STATES | {OrderState.WAITING_CUSTOMER_CONFIRMATION, OrderState.PREPARING}
        ):
            raise MediPickException(
                "ORDER_NOT_CANCELLABLE", 409,
                f"Orders in state {order.state.value} can no longer be cancelled.",
            )

        if await self._customer_already_committed(db, order):
            user = (await db.execute(select(User).where(User.id == customer.user_id))).scalar_one_or_none()
            self.apply_strike(customer, user=user)

        await self.transition(db, order, OrderState.CANCELLED, reason="Cancelled by customer")
        return customer.no_show_count

    async def _customer_already_committed(self, db: AsyncSession, order: Order) -> bool:
        if order.state == OrderState.PREPARING:
            return True
        if order.state == OrderState.WAITING_CUSTOMER_CONFIRMATION:
            accepted = await db.execute(
                select(Quote.id).where(Quote.order_id == order.id, Quote.status == QuoteStatus.ACCEPTED)
            )
            return accepted.first() is not None
        return False

    @staticmethod
    def apply_strike(customer: Customer, user: User | None = None) -> None:
        settings = get_core_settings()
        now = utcnow()
        customer.consecutive_pickups = 0
        customer.no_show_count += 1

        window_start = getattr(customer, "lockout_window_started_at", None)
        if window_start is None or (now - as_aware(window_start)) > timedelta(
            days=settings.STRIKE_ROLLING_WINDOW_DAYS
        ):
            customer.lockout_count_window = 0
            customer.lockout_window_started_at = now

        strike_limit = getattr(customer, "strike_limit", None) or settings.STRIKE_LIMIT
        if customer.no_show_count < strike_limit:
            return

        customer.lockout_count_window = getattr(customer, "lockout_count_window", 0) + 1
        cycle = customer.lockout_count_window

        if cycle == 1:
            customer.is_locked = True
            customer.locked_until = now + timedelta(hours=settings.LOCKOUT_HOURS)
            customer.restriction_reason = (
                f"Ordering paused for {settings.LOCKOUT_HOURS} hours after "
                f"{customer.no_show_count} late cancellations or missed pickups."
            )
        elif cycle == 2:
            if settings.ONLINE_PAYMENTS_ENABLED:
                customer.is_locked = False
                customer.locked_until = None
                customer.restriction_reason = (
                    "Pay at Counter is temporarily disabled due to repeated missed pickups. "
                    "Online prepayment remains available."
                )
            else:
                customer.is_locked = True
                customer.locked_until = now + timedelta(hours=settings.LOCKOUT_ESCALATED_HOURS)
                customer.restriction_reason = (
                    f"Ordering paused for {settings.LOCKOUT_ESCALATED_HOURS} hours after repeated missed pickups "
                    f"within {settings.STRIKE_ROLLING_WINDOW_DAYS} days (flagged for review)."
                )
            if user is not None:
                user.account_status = AccountStatus.RESTRICTED
                user.status_reason = customer.restriction_reason
        else:
            customer.is_locked = True
            customer.locked_until = None
            customer.restriction_reason = (
                f"Account suspended after repeated missed pickups or late cancellations "
                f"within {settings.STRIKE_ROLLING_WINDOW_DAYS} days. Contact MediPick Support to appeal."
            )
            if user is not None:
                user.account_status = AccountStatus.SUSPENDED
                user.is_active = False
                user.status_reason = customer.restriction_reason

    @staticmethod
    async def record_completed_pickup(db: AsyncSession, customer_id: uuid.UUID) -> None:
        settings = get_core_settings()
        customer = (await db.execute(select(Customer).where(Customer.id == customer_id))).scalar_one_or_none()
        if customer is None:
            return
        customer.consecutive_pickups = getattr(customer, "consecutive_pickups", 0) + 1
        if customer.consecutive_pickups < settings.STRIKE_RECOVERY_PICKUPS:
            return
        customer.consecutive_pickups = 0
        if customer.no_show_count > 0:
            customer.no_show_count -= 1
        strike_limit = getattr(customer, "strike_limit", None) or settings.STRIKE_LIMIT
        if customer.no_show_count < strike_limit and not customer.is_locked:
            user = (await db.execute(select(User).where(User.id == customer.user_id))).scalar_one_or_none()
            if user is not None and user.account_status == AccountStatus.RESTRICTED:
                user.account_status = AccountStatus.ACTIVE
                user.status_reason = None
                customer.restriction_reason = None

    async def expire_stale_pickups(
        self,
        db: AsyncSession,
        *,
        customer_id: uuid.UUID | None = None,
        pharmacy_id: uuid.UUID | None = None,
    ) -> int:
        """Cancel READY_FOR_PICKUP orders whose pickup deadline passed and apply a no-show strike."""
        now = utcnow()
        scope = [
            Order.state == OrderState.READY_FOR_PICKUP,
            Order.pickup_deadline.is_not(None),
            Order.pickup_deadline <= now,
        ]
        if customer_id is not None:
            scope.append(Order.customer_id == customer_id)
        if pharmacy_id is not None:
            scope.append(Order.pharmacy_id == pharmacy_id)

        orders = (await db.execute(select(Order).where(*scope))).scalars().all()
        expired = 0
        for order in orders:
            if order.pickup_extension_status == "PENDING":
                continue
            customer = (await db.execute(select(Customer).where(Customer.id == order.customer_id))).scalar_one_or_none()
            if customer is not None:
                user = (await db.execute(select(User).where(User.id == customer.user_id))).scalar_one_or_none()
                self.apply_strike(customer, user=user)
            await self.transition(
                db, order, OrderState.CANCELLED,
                reason="Pickup window expired — order was not collected before the deadline.",
            )
            expired += 1
        if expired:
            await db.flush()
        return expired


    async def expire_stale_quotes(
        self,
        db: AsyncSession,
        *,
        customer_id: uuid.UUID | None = None,
        pharmacy_id: uuid.UUID | None = None,
    ) -> int:
        """Cancel WAITING_CUSTOMER_CONFIRMATION orders whose latest quote expired.

        Shared by both backends (customer order list, pharmacy queue, stats). One query
        loads each waiting order's latest quote; every cancellation goes through
        transition() so customer and pharmacy are notified.
        """
        from sqlalchemy import func

        from medipick_core.utils.timeutil import as_aware

        scope = [Order.state == OrderState.WAITING_CUSTOMER_CONFIRMATION]
        if customer_id is not None:
            scope.append(Order.customer_id == customer_id)
        if pharmacy_id is not None:
            scope.append(Order.pharmacy_id == pharmacy_id)

        latest = (
            select(Quote.order_id, func.max(Quote.created_at).label("created_at"))
            .join(Order, Order.id == Quote.order_id)
            .where(*scope)
            .group_by(Quote.order_id)
            .subquery()
        )
        rows = (await db.execute(
            select(Order, Quote)
            .join(latest, latest.c.order_id == Order.id)
            .join(Quote, (Quote.order_id == latest.c.order_id) & (Quote.created_at == latest.c.created_at))
        )).all()

        now = utcnow()
        expired = 0
        seen: set[uuid.UUID] = set()
        for order, quote in rows:
            if order.id in seen:
                continue
            seen.add(order.id)
            if quote.status == QuoteStatus.EXPIRED or (
                quote.valid_until is not None and as_aware(quote.valid_until) <= now
            ):
                quote.status = QuoteStatus.EXPIRED
                order.sla_customer_confirm_deadline = None
                await self.transition(
                    db, order, OrderState.CANCELLED,
                    reason="Quote expired — not accepted within the time limit.",
                )
                expired += 1
        if expired:
            await db.flush()
        return expired


order_fsm = OrderFSM()

__all__ = [
    "OrderFSM",
    "order_fsm",
    "FREE_CANCEL_STATES",
    "TERMINAL_STATES",
]
