"""Order state machine: the transition table is the only way an order changes state."""
import asyncio
from types import SimpleNamespace

import pytest

from medipick_core.exceptions import MediPickException
from medipick_core.models.order import OrderState
from medipick_core.services.order_fsm import ALLOWED_TRANSITIONS, can_transition, order_fsm

S = OrderState


@pytest.mark.parametrize("current,new", [
    (S.WAITING_PHARMACY_CONFIRMATION, S.WAITING_CUSTOMER_CONFIRMATION),
    (S.WAITING_CUSTOMER_CONFIRMATION, S.PREPARING),
    (S.PREPARING, S.READY_FOR_PICKUP),
    (S.READY_FOR_PICKUP, S.COMPLETED),
    (S.COMPLETED, S.ISSUE_REPORTED),
    (S.ISSUE_REPORTED, S.RESOLVED),
    (S.PREPARING, S.CANCELLED),
])
def test_allowed_transitions(current, new):
    assert can_transition(current, new)


@pytest.mark.parametrize("current,new", [
    (S.PREPARING, S.COMPLETED),             # pickup must go through READY_FOR_PICKUP (PIN check)
    (S.WAITING_PHARMACY_CONFIRMATION, S.COMPLETED),
    (S.COMPLETED, S.PREPARING),
    (S.CANCELLED, S.PREPARING),
    (S.CLOSED, S.READY_FOR_PICKUP),
    (S.REJECTED, S.WAITING_PHARMACY_CONFIRMATION),
    (S.READY_FOR_PICKUP, S.PREPARING),
])
def test_rejected_transitions(current, new):
    assert not can_transition(current, new)


def test_terminal_states_have_no_exits():
    for terminal in (S.CANCELLED, S.CLOSED, S.REJECTED):
        assert ALLOWED_TRANSITIONS[terminal] == frozenset()


def test_every_state_is_in_the_table():
    assert set(ALLOWED_TRANSITIONS) == set(OrderState)


def test_illegal_transition_raises_409_without_touching_the_order():
    order = SimpleNamespace(state=S.COMPLETED)
    with pytest.raises(MediPickException) as exc:
        asyncio.run(order_fsm.transition(None, order, S.PREPARING))
    assert exc.value.status_code == 409
    assert exc.value.code == "INVALID_TRANSITION"
    assert order.state == S.COMPLETED


def test_same_state_is_a_no_op():
    order = SimpleNamespace(state=S.PREPARING)
    asyncio.run(order_fsm.transition(None, order, S.PREPARING))
    assert order.state == S.PREPARING


def test_tiered_strike_escalation(monkeypatch):
    from medipick_core.config import CoreSettings, configure_core
    from medipick_core.models.user import AccountStatus

    configure_core(CoreSettings(ONLINE_PAYMENTS_ENABLED=True))
    customer = SimpleNamespace(
        no_show_count=0,
        strike_limit=3,
        is_locked=False,
        locked_until=None,
        lockout_count_window=0,
        lockout_window_started_at=None,
        consecutive_pickups=2,
        restriction_reason=None,
    )
    user = SimpleNamespace(account_status=AccountStatus.ACTIVE, is_active=True, status_reason=None)

    # Strikes 1 & 2: warning only, no lock
    order_fsm.apply_strike(customer, user=user)
    order_fsm.apply_strike(customer, user=user)
    assert customer.no_show_count == 2
    assert customer.consecutive_pickups == 0
    assert customer.is_locked is False

    # Strike 3 (Tier 1): 2-hour cooldown
    order_fsm.apply_strike(customer, user=user)
    assert customer.is_locked is True
    assert customer.locked_until is not None
    assert customer.lockout_count_window == 1

    # Simulate cooldown expiry stepping back to 2 strikes; next strike hits Tier 2 (Prepay Only)
    customer.is_locked = False
    customer.locked_until = None
    customer.no_show_count = 2
    order_fsm.apply_strike(customer, user=user)
    assert customer.lockout_count_window == 2
    assert customer.is_locked is False
    assert user.account_status == AccountStatus.RESTRICTED

    # Next strike hits Tier 3: account suspended pending review
    customer.no_show_count = 2
    order_fsm.apply_strike(customer, user=user)
    assert customer.lockout_count_window == 3
    assert customer.is_locked is True
    assert customer.locked_until is None
    assert user.account_status == AccountStatus.SUSPENDED
    assert user.is_active is False
    configure_core(CoreSettings())
