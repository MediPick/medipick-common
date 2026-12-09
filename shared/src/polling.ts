import type { VisibilitySource } from './visibility';
import { alwaysVisible } from './visibility';

/**
 * Polling cadence for every MediPick UI (milliseconds). Never hard-code these in a screen.
 * Realtime chat uses Socket.IO; everything else polls (zero-cost hosting: no Redis/broker).
 */
export const POLL_INTERVALS = {
  /** Pharmacy notification bell: fast while staff are active, slower when idle. */
  bellActive: 5_000,
  bellIdle: 15_000,
  /** Customer notification bell. */
  customerBell: 15_000,
  /** Customer order list/detail while an order is in flight, and when nothing is pending. */
  customerOrdersActive: 5_000,
  customerOrdersIdle: 15_000,
  /** Chat inbox fallback refresh (messages themselves arrive over the socket). */
  chatListCustomer: 4_000,
  chatListPharmacy: 20_000,
  /** Pharmacy "ready for pickup" board. */
  readyScreen: 10_000,
  /** How long without user input before a screen counts as idle. */
  idleAfter: 60_000,
} as const;

export interface PollerOptions<T> {
  /** One poll. Throwing marks the poller offline until a later poll succeeds. */
  fetch: () => Promise<T>;
  onData: (data: T) => void;
  /** Interval while active; `idleIntervalMs` (if given) once `setIdle(true)` is called. */
  intervalMs: number;
  idleIntervalMs?: number;
  visibility?: VisibilitySource;
  onOfflineChange?: (offline: boolean) => void;
  /** Poll immediately on start (default true). */
  immediate?: boolean;
}

export interface Poller {
  start(): void;
  stop(): void;
  /** Poll now (e.g. after the user acts) and reset the timer. */
  refresh(): Promise<void>;
  setIdle(idle: boolean): void;
  readonly offline: boolean;
}

/**
 * Adaptive poller: pauses while the app is hidden, polls once on return, never overlaps
 * requests, and reports an `offline` state after a failed poll.
 */
export function createPoller<T>(opts: PollerOptions<T>): Poller {
  const visibility = opts.visibility ?? alwaysVisible;
  let timer: ReturnType<typeof setTimeout> | null = null;
  let running = false;
  let inFlight: Promise<void> | null = null;
  let idle = false;
  let offline = false;
  let unsubscribe: (() => void) | null = null;

  const setOffline = (value: boolean) => {
    if (offline === value) return;
    offline = value;
    opts.onOfflineChange?.(value);
  };

  const clear = () => {
    if (timer !== null) clearTimeout(timer);
    timer = null;
  };

  const schedule = () => {
    clear();
    if (!running || !visibility.isVisible()) return;
    const ms = idle && opts.idleIntervalMs ? opts.idleIntervalMs : opts.intervalMs;
    timer = setTimeout(() => void tick(), ms);
  };

  const tick = (): Promise<void> => {
    if (inFlight) return inFlight;
    inFlight = (async () => {
      try {
        const data = await opts.fetch();
        setOffline(false);
        if (running) opts.onData(data);
      } catch {
        setOffline(true);
      } finally {
        inFlight = null;
        schedule();
      }
    })();
    return inFlight;
  };

  return {
    start() {
      if (running) return;
      running = true;
      unsubscribe = visibility.subscribe((visible) => {
        if (visible) void tick();
        else clear();
      });
      if (opts.immediate === false) schedule();
      else if (visibility.isVisible()) void tick();
    },
    stop() {
      running = false;
      clear();
      unsubscribe?.();
      unsubscribe = null;
    },
    refresh() {
      clear();
      return tick();
    },
    setIdle(value: boolean) {
      if (idle === value) return;
      idle = value;
      if (running && !inFlight) schedule();
    },
    get offline() {
      return offline;
    },
  };
}

/**
 * Ids in `items` that were not in `seen`. The first call (seen === null) returns nothing,
 * so a notification chime only plays for items that arrive after the screen loaded.
 */
export function newIds<T extends { id: string }>(seen: ReadonlySet<string> | null, items: readonly T[]): string[] {
  if (seen === null) return [];
  return items.filter((i) => !seen.has(i.id)).map((i) => i.id);
}
