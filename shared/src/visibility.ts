/**
 * Where a UI reports whether it is in the foreground.
 * Web: document.visibilityState. React Native: AppState (adapter lives in the app, see
 * medipick-customer-ui). Polls and sockets pause while hidden.
 */
export interface VisibilitySource {
  isVisible(): boolean;
  /** Calls back with the new visibility; returns an unsubscribe function. */
  subscribe(listener: (visible: boolean) => void): () => void;
}

/** Always visible — for tests and server-side code. */
export const alwaysVisible: VisibilitySource = {
  isVisible: () => true,
  subscribe: () => () => undefined,
};

/** Browser tab visibility. Safe to call during SSR (falls back to always visible). */
export function webVisibility(): VisibilitySource {
  if (typeof document === 'undefined') return alwaysVisible;
  return {
    isVisible: () => document.visibilityState !== 'hidden',
    subscribe(listener) {
      const handler = () => listener(document.visibilityState !== 'hidden');
      document.addEventListener('visibilitychange', handler);
      return () => document.removeEventListener('visibilitychange', handler);
    },
  };
}
