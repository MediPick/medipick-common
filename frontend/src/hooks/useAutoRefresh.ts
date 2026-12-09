'use client';

import { useEffect, useRef } from 'react';

/**
 * Quietly runs `onRefresh` on a background interval and whenever the browser
 * tab regains focus or visibility, skipping ticks while hidden.
 */
export function useAutoRefresh(
  onRefresh: () => void | Promise<void>,
  options: { intervalMs?: number; enabled?: boolean } = {}
): void {
  const { intervalMs = 15000, enabled = true } = options;
  const callbackRef = useRef(onRefresh);

  useEffect(() => {
    callbackRef.current = onRefresh;
  }, [onRefresh]);

  useEffect(() => {
    if (!enabled) return;

    const trigger = () => {
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') {
        return;
      }
      void callbackRef.current();
    };

    const handleVisibility = () => {
      if (document.visibilityState === 'visible') {
        trigger();
      }
    };

    window.addEventListener('focus', trigger);
    document.addEventListener('visibilitychange', handleVisibility);
    const id = window.setInterval(trigger, intervalMs);

    return () => {
      window.removeEventListener('focus', trigger);
      document.removeEventListener('visibilitychange', handleVisibility);
      window.clearInterval(id);
    };
  }, [intervalMs, enabled]);
}
