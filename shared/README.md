# @medipick/shared

Plain TypeScript used by every MediPick UI (customer app, pharmacy UI, admin web).

| Module | What it holds |
|---|---|
| `contracts/types.ts` | Canonical API contract types (orders, notifications, chat, staff roles, stats, envelope + `PaginationMeta`). `medipick-common/contracts/types.ts` re-exports it. |
| `api/client.ts` | `createAuthSession` (token store + single-flight refresh), `createApiClient` (envelope unwrap, `ApiError`, `AuthExpiredError`), `qs`, `apiBaseUrl`, `errorMessage`. |
| `realtime/` | Socket.IO contract (`SOCKET_NAMESPACE`, `SOCKET_EVENTS`, `orderRoom`) and `connectOrderChat` (token callback, one refresh on `unauthorized`, pause while hidden). |
| `polling.ts` | `POLL_INTERVALS`, `createPoller` (adaptive, pauses while hidden, offline state), `newIds`. |
| `visibility.ts` | `VisibilitySource`, `webVisibility()`; the React Native `AppState` adapter lives in the app. |
| `utils/` | LKR currency, Asia/Colombo dates, Sri Lankan phone numbers. |

Rules: no React, no `window`/`document`/`localStorage` at module load, no runtime dependencies
(`socket.io-client`'s `io` and the token store are injected by each app).

Check: `npx tsc --noEmit` (or `npm run typecheck`).
