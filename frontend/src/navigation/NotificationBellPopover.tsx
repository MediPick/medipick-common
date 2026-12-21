'use client';

import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Banknote,
  Bell,
  CheckCheck,
  Clock,
  CloudOff,
  Megaphone,
  MessageSquare,
  Package,
  ShieldCheck,
  Trash2,
} from 'lucide-react';

export interface BellNotificationItem {
  id: string;
  title: string;
  body: string;
  category?: string;
  read: boolean;
  createdAt: string;
}

export interface BellAnnouncementItem {
  id: string;
  title: string;
  body: string;
  severity?: string;
  category?: string;
}

export interface NotificationBellPopoverProps<T extends BellNotificationItem = BellNotificationItem> {
  notifications: T[];
  unreadCount: number;
  announcements?: BellAnnouncementItem[];
  onRefresh?: () => void | Promise<void>;
  onMarkAllRead: () => void | Promise<void>;
  onClearRead?: () => void | Promise<void>;
  onSelectNotification: (notification: T) => void;
  emptyHint?: string;
  /** The last poll failed: keep showing the last list and say it may be out of date. */
  offline?: boolean;
}

function formatAgo(iso: string): string {
  const mins = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 1) return 'Just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

function renderCategoryIcon(category?: string): React.ReactNode {
  switch (category) {
    case 'inventory':
      return <AlertTriangle size={14} className="text-amber-600 dark:text-amber-400" />;
    case 'patients':
      return <MessageSquare size={14} className="text-rose-600 dark:text-rose-400" />;
    case 'compliance':
      return <ShieldCheck size={14} className="text-amber-600 dark:text-amber-400" />;
    case 'financials':
      return <Banknote size={14} className="text-emerald-600 dark:text-emerald-400" />;
    case 'orders':
      return <Package size={14} className="text-[#1D6F72] dark:text-teal-300" />;
    default:
      return <Bell size={14} className="text-slate-500" />;
  }
}

/**
 * Shared Header Notification Bell & Popover shared across web portals
 * (Pharmacy Portal and Platform Admin Portal).
 */
export function NotificationBellPopover<T extends BellNotificationItem>({
  notifications,
  unreadCount,
  announcements = [],
  onRefresh,
  onMarkAllRead,
  onClearRead,
  onSelectNotification,
  emptyHint = 'New orders, stock updates, and alerts will appear here.',
  offline = false,
}: NotificationBellPopoverProps<T>) {
  const [isOpen, setIsOpen] = useState(false);
  const [filter, setFilter] = useState<'all' | 'unread' | 'notices'>('all');
  const [page, setPage] = useState(1);
  const pageSize = 6;
  const popoverRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!isOpen) return;

    const handleOutsidePointerDown = (event: PointerEvent) => {
      if (event.target instanceof Node && !popoverRef.current?.contains(event.target)) {
        setIsOpen(false);
      }
    };

    document.addEventListener('pointerdown', handleOutsidePointerDown);
    return () => document.removeEventListener('pointerdown', handleOutsidePointerDown);
  }, [isOpen]);

  const visibleNotifs = filter === 'unread' ? notifications.filter((n) => !n.read) : notifications;
  const totalPages = Math.max(1, Math.ceil(visibleNotifs.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pagedNotifs = visibleNotifs.slice((safePage - 1) * pageSize, safePage * pageSize);
  const badgeText = unreadCount > 99 ? '99+' : String(unreadCount);

  return (
    <div ref={popoverRef} className="relative shrink-0">
      <button
        type="button"
        aria-label={offline ? 'Open notifications (connection lost)' : 'Open notifications'}
        onClick={() => {
          const next = !isOpen;
          setIsOpen(next);
          if (next && onRefresh) void onRefresh();
        }}
        title={offline ? 'Notifications · Reconnecting' : 'Notifications'}
        className="relative w-9 h-9 rounded-full flex items-center justify-center transition-colors hover:bg-slate-100 dark:hover:bg-slate-800/70 focus:outline-none cursor-pointer shrink-0"
        style={{
          background: isOpen ? 'var(--brand-bg-soft)' : 'transparent',
          color: isOpen || unreadCount > 0 ? 'var(--brand-text)' : 'var(--text-muted)',
        }}
      >
        <Bell size={18} strokeWidth={2} />
        {offline && unreadCount === 0 && (
          <span
            aria-hidden="true"
            className="absolute top-1 right-1 w-2.5 h-2.5 rounded-full bg-amber-500 border-2"
            style={{ borderColor: 'var(--bg-surface)' }}
          />
        )}
        {unreadCount > 0 && (
          <span
            className="absolute top-0.5 right-0.5 min-w-[16px] h-[16px] px-1 rounded-full bg-rose-500 text-white text-[9px] font-black flex items-center justify-center shadow-sm border-2"
            style={{ borderColor: 'var(--bg-surface)' }}
          >
            {badgeText}
          </span>
        )}
      </button>

      {isOpen && (
        <>
          <div className="absolute right-0 mt-2 w-80 sm:w-96 rounded-3xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#0C1D1F] shadow-2xl z-50 overflow-hidden">
            {/* Popover Header */}
            <div className="p-3.5 border-b flex items-center justify-between gap-2" style={{ borderColor: 'var(--border-subtle)' }}>
              <h3 className="font-heading font-black text-sm" style={{ color: 'var(--text-primary)' }}>
                Notifications
              </h3>
              <div className="flex items-center gap-1">
                {unreadCount > 0 && (
                  <button
                    type="button"
                    onClick={() => void onMarkAllRead()}
                    className="text-[11px] font-bold flex items-center gap-1 px-2 py-1 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer shrink-0"
                    style={{ color: 'var(--brand-text)' }}
                  >
                    <CheckCheck size={13} />
                    <span>Mark all read</span>
                  </button>
                )}
                {onClearRead && notifications.some((n) => n.read) && (
                  <button
                    type="button"
                    onClick={() => void onClearRead()}
                    className="text-[11px] font-bold flex items-center gap-1 px-2 py-1 rounded-lg text-slate-500 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/30 cursor-pointer shrink-0 transition-colors"
                    title="Clear already-read notifications"
                  >
                    <Trash2 size={12} />
                    <span>Clear read</span>
                  </button>
                )}
              </div>
            </div>

            {offline && (
              <div
                role="status"
                className="px-3.5 py-2 border-b flex items-center gap-2 text-[11px] font-bold bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-300"
                style={{ borderColor: 'var(--border-subtle)' }}
              >
                <CloudOff size={13} className="shrink-0" />
                <span>Reconnecting · showing the last update</span>
              </div>
            )}

            {/* Filter Tabs */}
            <div
              className="px-3.5 py-2 border-b flex items-center gap-1.5 flex-wrap"
              style={{ borderColor: 'var(--border-subtle)', background: 'var(--bg-surface-subtle)' }}
            >
              {(['all', 'unread', ...(announcements.length > 0 ? (['notices'] as const) : [])] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => {
                    setFilter(tab);
                    setPage(1);
                  }}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-bold transition-colors cursor-pointer ${
                    filter === tab
                      ? 'bg-[#1D6F72] text-white'
                      : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
                  }`}
                >
                  {tab === 'all'
                    ? `All (${notifications.length})`
                    : tab === 'unread'
                    ? `Unread (${unreadCount})`
                    : `Notices (${announcements.length})`}
                </button>
              ))}
            </div>

            {/* Notification Items */}
            <div className="max-h-96 overflow-y-auto divide-y" style={{ borderColor: 'var(--border-subtle)' }}>
              {announcements.length > 0 && filter !== 'unread' && (
                <div className="p-2.5 space-y-2" style={{ background: 'var(--bg-surface-subtle)' }}>
                  {announcements.map((a) => (
                    <div
                      key={a.id}
                      className={`p-2.5 rounded-2xl border flex items-start gap-2.5 ${
                        a.severity === 'CRITICAL'
                          ? 'bg-rose-50/90 dark:bg-rose-950/40 border-rose-200 dark:border-rose-800/60 text-rose-900 dark:text-rose-200'
                          : 'bg-teal-50/90 dark:bg-teal-950/40 border-teal-200/80 dark:border-teal-800/60 text-teal-950 dark:text-teal-100'
                      }`}
                    >
                      <div className="w-6 h-6 rounded-lg bg-white/80 dark:bg-black/20 flex items-center justify-center shrink-0 mt-0.5">
                        <Megaphone size={13} className={a.severity === 'CRITICAL' ? 'text-rose-600' : 'text-[#1D6F72] dark:text-teal-300'} />
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="text-[11px] font-extrabold leading-snug">{a.title}</div>
                        <p className="text-[11px] opacity-85 mt-0.5 leading-snug">{a.body}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {filter === 'notices' ? null : visibleNotifs.length === 0 ? (
                <div className="py-10 px-4 text-center space-y-1.5">
                  <Bell size={22} className="mx-auto text-slate-300 dark:text-slate-600" />
                  <p className="text-xs font-bold" style={{ color: 'var(--text-primary)' }}>
                    {filter === 'unread' ? 'All caught up' : 'No notifications yet'}
                  </p>
                  <p className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    {filter === 'unread' ? 'You have no unread notifications.' : emptyHint}
                  </p>
                </div>
              ) : (
                pagedNotifs.map((n) => (
                  <button
                    key={n.id}
                    type="button"
                    onClick={() => {
                      setIsOpen(false);
                      onSelectNotification(n);
                    }}
                    className="w-full text-left p-3.5 transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/50 flex items-start gap-2.5 cursor-pointer"
                    style={{
                      background: !n.read ? 'var(--brand-bg-soft)' : 'transparent',
                    }}
                  >
                    <div
                      className="w-7 h-7 rounded-xl border flex items-center justify-center shrink-0 mt-0.5"
                      style={{ background: 'var(--bg-surface)', borderColor: 'var(--border-default)' }}
                    >
                      {renderCategoryIcon(n.category)}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-extrabold truncate" style={{ color: 'var(--text-primary)' }}>
                          {n.title}
                        </span>
                        {!n.read && <span className="w-2 h-2 rounded-full bg-rose-500 shrink-0" />}
                      </div>
                      <p className="text-[11px] line-clamp-2 mt-0.5 leading-snug" style={{ color: 'var(--text-secondary)' }}>
                        {n.body}
                      </p>
                      <div className="flex items-center gap-1 mt-1 text-[10px]" style={{ color: 'var(--text-muted)' }}>
                        <Clock size={10} />
                        <span>{formatAgo(n.createdAt)}</span>
                      </div>
                    </div>
                  </button>
                ))
              )}
            </div>

            {filter !== 'notices' && totalPages > 1 && (
              <div
                className="px-3.5 py-2 border-t flex items-center justify-between text-[11px]"
                style={{ borderColor: 'var(--border-subtle)', background: 'var(--bg-surface-subtle)' }}
              >
                <span style={{ color: 'var(--text-muted)' }}>
                  {(safePage - 1) * pageSize + 1}–{Math.min(safePage * pageSize, visibleNotifs.length)} of {visibleNotifs.length}
                </span>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    disabled={safePage <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="px-2 py-0.5 rounded-lg border font-bold disabled:opacity-40 disabled:cursor-not-allowed hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
                    style={{ borderColor: 'var(--border-default)', color: 'var(--text-secondary)' }}
                  >
                    Prev
                  </button>
                  <span className="font-mono font-bold px-1" style={{ color: 'var(--text-primary)' }}>
                    {safePage}/{totalPages}
                  </span>
                  <button
                    type="button"
                    disabled={safePage >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="px-2 py-0.5 rounded-lg border font-bold disabled:opacity-40 disabled:cursor-not-allowed hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
                    style={{ borderColor: 'var(--border-default)', color: 'var(--text-secondary)' }}
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
