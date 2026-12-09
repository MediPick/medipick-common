import asyncio
from datetime import datetime, timezone
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from medipick_core.models.order import OrderState
from medipick_core.models.user import UserRole
from medipick_core.services import chat_service as chat_service_module
from medipick_core.services.chat_service import ChatService


@pytest.mark.parametrize("has_unread_message", [False, True])
def test_customer_chat_notification_is_sent_once_per_unread_streak(
    monkeypatch, has_unread_message: bool
) -> None:
    async def run() -> None:
        pharmacy_id = uuid.uuid4()
        order = SimpleNamespace(
            id=uuid.uuid4(),
            customer_id=uuid.uuid4(),
            pharmacy_id=pharmacy_id,
            order_number="#MP123456",
            state=OrderState.PREPARING,
        )
        customer = SimpleNamespace(username="Patient")
        user = SimpleNamespace(id=uuid.uuid4(), role=UserRole.CUSTOMER)
        session = SimpleNamespace(id=uuid.uuid4())
        db = SimpleNamespace(
            execute=AsyncMock(side_effect=[
                SimpleNamespace(),
                SimpleNamespace(first=lambda: object() if has_unread_message else None),
            ]),
            flush=AsyncMock(),
            commit=AsyncMock(),
            add=MagicMock(side_effect=lambda message: setattr(message, "id", uuid.uuid4())),
        )
        service = ChatService()
        monkeypatch.setattr(service, "authorized_order", AsyncMock(return_value=(order, customer)))
        monkeypatch.setattr(service, "_session_for", AsyncMock(return_value=session))
        monkeypatch.setattr(service, "_clean_attachment", AsyncMock(return_value=None))
        notify_staff = AsyncMock()
        monkeypatch.setattr(chat_service_module.notification_service, "notify_pharmacy_staff", notify_staff)

        async def flush_message() -> None:
            message = db.add.call_args.args[0]
            message.sent_at = datetime.now(timezone.utc)
            message.is_read = False

        db.flush.side_effect = flush_message

        await service.send(db, user, order.id, "Can you help me?")

        assert "FOR UPDATE" in str(db.execute.call_args_list[0].args[0])
        if has_unread_message:
            notify_staff.assert_not_awaited()
        else:
            notify_staff.assert_awaited_once()
            assert notify_staff.await_args.args[1] == pharmacy_id
            assert notify_staff.await_args.args[2].value == "CHAT_MESSAGE"
            assert notify_staff.await_args.kwargs["order_id"] == order.id

    asyncio.run(run())
