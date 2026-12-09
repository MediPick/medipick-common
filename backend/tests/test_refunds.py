"""Refunds for cash (Pay at Counter) orders: right amount, one notification, idempotent."""
import asyncio
import importlib
import uuid
from types import SimpleNamespace

import pytest

from medipick_core.models.order import PaymentMethod
payment_module = importlib.import_module("medipick_core.services.payment_service")
payment_service = payment_module.payment_service


class FakeDB:
    async def flush(self):
        pass

    async def execute(self, _stmt):  # pragma: no cover - cash orders never query transactions
        raise AssertionError("cash refunds must not look up gateway transactions")


@pytest.fixture
def sent(monkeypatch):
    calls = []

    async def notify_customer(db, customer_id, ntype, title, body, **kw):
        calls.append((title, body))

    monkeypatch.setattr(payment_module.notification_service, "notify_customer", notify_customer)
    return calls


def _cash_order(total=1500.0, paid=True, refunded=None):
    return SimpleNamespace(
        id=uuid.uuid4(), customer_id=uuid.uuid4(), order_number="MP-1001",
        payment_method=PaymentMethod.PAY_AT_COUNTER, is_paid=paid,
        total_amount=total, refund_amount=refunded, refund_status=None,
    )


def test_full_cash_refund_records_amount_and_notifies_once(sent):
    order = _cash_order()
    refunded = asyncio.run(payment_service.refund_order(FakeDB(), order))
    assert refunded == 1500.0
    assert order.refund_amount == 1500.0
    assert order.refund_status == "REFUNDED"
    assert len(sent) == 1
    assert "at the pharmacy counter" in sent[0][1]


def test_refund_is_idempotent(sent):
    order = _cash_order()
    asyncio.run(payment_service.refund_order(FakeDB(), order))
    again = asyncio.run(payment_service.refund_order(FakeDB(), order))
    assert again == 0.0
    assert order.refund_amount == 1500.0
    assert len(sent) == 1


def test_partial_refund_is_capped_at_what_remains(sent):
    order = _cash_order(refunded=1000.0)
    refunded = asyncio.run(payment_service.refund_order(FakeDB(), order, 900.0))
    assert refunded == 500.0
    assert order.refund_amount == 1500.0
    assert order.refund_status == "REFUNDED"


def test_partial_refund_marks_partial(sent):
    order = _cash_order()
    asyncio.run(payment_service.refund_order(FakeDB(), order, 200.0))
    assert order.refund_amount == 200.0
    assert order.refund_status == "PARTIAL"


def test_unpaid_order_refunds_nothing(sent):
    order = _cash_order(paid=False)
    assert asyncio.run(payment_service.refund_order(FakeDB(), order)) == 0.0
    assert order.refund_amount is None
    assert sent == []


def test_notify_false_leaves_messaging_to_the_caller(sent):
    order = _cash_order()
    asyncio.run(payment_service.refund_order(FakeDB(), order, notify=False))
    assert order.refund_amount == 1500.0
    assert sent == []
