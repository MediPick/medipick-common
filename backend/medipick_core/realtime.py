"""
MediPick Core — Socket.IO order-chat realtime (library).

Contract (mirrored in contracts/types.ts):
  * transport path: /socket.io/ ; namespace: "/api/v1"
  * handshake: auth = { token: "Bearer <access token>" }, query = { orderId }
  * room per order: "order:{orderId}"
  * server → client events: `new_message` (ChatMessageOut), `messages_read` (MessagesReadEvent)

Only ONE process runs the server (the customer backend). It calls
`create_socket_server()` and `install_chat_emitters(sio)`. Cloud Run must keep
that service at a single instance until a broker is added (agreed upgrade path:
Postgres LISTEN/NOTIFY client manager — no Redis).
"""
from __future__ import annotations

import logging
import uuid
from urllib.parse import parse_qs

import socketio
from jose import JWTError
# Socket.IO's own exception (shadows the builtin): only this one becomes a `connect_error`.
from socketio.exceptions import ConnectionRefusedError

from medipick_core.database import AsyncSessionLocal
from medipick_core.security import decode_access_token

logger = logging.getLogger(__name__)

NAMESPACE = "/api/v1"
EVENT_NEW_MESSAGE = "new_message"
EVENT_MESSAGES_READ = "messages_read"


def order_room(order_id: uuid.UUID | str) -> str:
    return f"order:{order_id}"


class OrderChatNamespace(socketio.AsyncNamespace):

    async def on_connect(self, sid, environ, auth=None):
        from medipick_core.services.chat_service import chat_service

        token = str((auth or {}).get("token", "")).removeprefix("Bearer ").strip()
        order_id_raw = parse_qs(environ.get("QUERY_STRING", "")).get("orderId", [""])[0]
        try:
            payload = decode_access_token(token)
            if payload.get("scope", "full") != "full":
                raise ConnectionRefusedError("unauthorized")
            user_id = uuid.UUID(payload["sub"])
            order_id = uuid.UUID(order_id_raw)
        except (JWTError, KeyError, ValueError):
            raise ConnectionRefusedError("unauthorized")

        async with AsyncSessionLocal() as db:
            allowed = await chat_service.can_access(db, user_id, order_id)
        if not allowed:
            raise ConnectionRefusedError("unauthorized")

        await self.enter_room(sid, order_room(order_id))
        logger.info("socket joined an order room")

    async def on_disconnect(self, sid):
        logger.debug("socket disconnected")


def create_socket_server(cors_origins: list[str]) -> socketio.AsyncServer:
    sio = socketio.AsyncServer(
        async_mode="asgi",
        cors_allowed_origins="*" if "*" in cors_origins else cors_origins,
    )
    sio.register_namespace(OrderChatNamespace(NAMESPACE))
    return sio


def install_chat_emitters(sio: socketio.AsyncServer) -> None:
    """Route chat_service broadcasts to this server's order rooms."""
    from medipick_core.services.chat_service import chat_service

    async def emit_new_message(order_id: uuid.UUID, payload: dict) -> None:
        await sio.emit(EVENT_NEW_MESSAGE, payload, room=order_room(order_id), namespace=NAMESPACE)

    async def emit_messages_read(order_id: uuid.UUID, payload: dict) -> None:
        await sio.emit(EVENT_MESSAGES_READ, payload, room=order_room(order_id), namespace=NAMESPACE)

    chat_service.set_emitter(emit_new_message, emit_messages_read)
