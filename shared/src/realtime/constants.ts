/**
 * Order-chat realtime contract (medipick_core.realtime). Only the customer backend hosts
 * the Socket.IO server; pharmacy staff connect to it with their staff token.
 */
export const SOCKET_NAMESPACE = '/api/v1';

export const SOCKET_EVENTS = {
  newMessage: 'new_message',
  messagesRead: 'messages_read',
} as const;

/** Error message the server uses when it refuses a connection (bad/expired token or no access). */
export const SOCKET_UNAUTHORIZED = 'unauthorized';

export const orderRoom = (orderId: string) => `order:${orderId}`;
