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
