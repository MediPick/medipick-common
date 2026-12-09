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
from medipick_core.security import generate_otp
from medipick_core.services.notification_service import notification_service
from medipick_core.services.payment_service import payment_service
from medipick_core.services.stock_service import stock_service
from medipick_core.utils.timeutil import utcnow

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

        if new_state == OrderState.READY_FOR_PICKUP:
            pickup_hours = get_core_settings().PICKUP_WINDOW_HOURS
            order.pickup_code = generate_otp()
            order.pickup_code_verified = False
            order.pickup_deadline = now + timedelta(hours=pickup_hours)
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

        if notify and new_state in _NOTIFICATIONS:
            ntype, title, body = _NOTIFICATIONS[new_state]
            pharmacy_name = order.pharmacy.name if hasattr(order, "pharmacy") and order.pharmacy else "Pharmacy"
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
            self.apply_strike(customer)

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
    def apply_strike(customer: Customer) -> None:
        lockout_hours = get_core_settings().LOCKOUT_HOURS
        customer.no_show_count += 1
        if customer.no_show_count >= customer.strike_limit:
            customer.is_locked = True
            customer.locked_until = utcnow() + timedelta(hours=lockout_hours)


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
