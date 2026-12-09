import type { ChatMessage, MessagesReadEvent } from '../contracts/types';
import type { VisibilitySource } from '../visibility';
import { alwaysVisible } from '../visibility';
import { SOCKET_EVENTS, SOCKET_UNAUTHORIZED } from './constants';

/** The part of a socket.io-client Socket this module uses (keeps @medipick/shared dependency-free). */
export interface SocketLike {
  connected: boolean;
  connect(): unknown;
  disconnect(): unknown;
  on(event: string, listener: (...args: any[]) => void): unknown;
  off(event: string, listener?: (...args: any[]) => void): unknown;
}

/** socket.io-client's `io` — injected so web and React Native can load it their own way. */
export type IoFactory = (url: string, options: Record<string, unknown>) => SocketLike;

export interface OrderChatSocketOptions {
  io: IoFactory;
  /** Customer backend API base, e.g. http://localhost:8000/api/v1 (path = Socket.IO namespace). */
  url: string;
  orderId: string;
  /** Read fresh on every (re)connect so a refreshed token is always used. */
  getAccessToken: () => string | null | Promise<string | null>;
  /** One token refresh when the server answers `unauthorized`; reject to give up. */
  refresh?: () => Promise<unknown>;
  onMessage: (message: ChatMessage) => void;
  onMessagesRead?: (event: MessagesReadEvent) => void;
  /** Disconnect while hidden, reconnect when visible again. */
  visibility?: VisibilitySource;
  onStatusChange?: (status: 'connected' | 'disconnected' | 'unauthorized') => void;
}

/** Live updates for one order's chat. Returns a function that closes the connection. */
export function connectOrderChat(opts: OrderChatSocketOptions): () => void {
  const visibility = opts.visibility ?? alwaysVisible;
  let closed = false;
  let refreshedOnce = false;

  const socket = opts.io(opts.url, {
    // Callback form: socket.io calls it on every connect/reconnect.
    auth: (cb: (data: { token: string }) => void) => {
      Promise.resolve(opts.getAccessToken())
        .then((token) => cb({ token: `Bearer ${token ?? ''}` }))
        .catch(() => cb({ token: '' }));
    },
    query: { orderId: opts.orderId },
    transports: ['websocket'],
    reconnection: true,
    reconnectionDelayMax: 10_000,
    autoConnect: visibility.isVisible(),
  });

  const onConnect = () => {
    refreshedOnce = false;
    opts.onStatusChange?.('connected');
  };
  const onDisconnect = () => opts.onStatusChange?.('disconnected');
  const onConnectError = (err: { message?: string }) => {
    if (err?.message !== SOCKET_UNAUTHORIZED) return; // network errors: socket.io keeps retrying
    if (!opts.refresh || refreshedOnce) {
      opts.onStatusChange?.('unauthorized');
      return;
    }
    refreshedOnce = true;
    opts
      .refresh()
      .then(() => {
        if (!closed && visibility.isVisible()) socket.connect();
      })
      .catch(() => opts.onStatusChange?.('unauthorized'));
  };

  socket.on('connect', onConnect);
  socket.on('disconnect', onDisconnect);
  socket.on('connect_error', onConnectError);
  socket.on(SOCKET_EVENTS.newMessage, opts.onMessage);
  if (opts.onMessagesRead) socket.on(SOCKET_EVENTS.messagesRead, opts.onMessagesRead);

  const unsubscribeVisibility = visibility.subscribe((visible) => {
    if (closed) return;
    if (visible && !socket.connected) socket.connect();
    if (!visible && socket.connected) socket.disconnect();
  });

  return () => {
    closed = true;
    unsubscribeVisibility();
    socket.off('connect', onConnect);
    socket.off('disconnect', onDisconnect);
    socket.off('connect_error', onConnectError);
    socket.off(SOCKET_EVENTS.newMessage, opts.onMessage);
    if (opts.onMessagesRead) socket.off(SOCKET_EVENTS.messagesRead, opts.onMessagesRead);
    socket.disconnect();
  };
}
