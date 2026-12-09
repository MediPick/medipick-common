'use client';

import React from 'react';
import { ChevronRight, Eye, Loader2, MessageSquare, Package } from 'lucide-react';

/** One row of the consultation inbox (already formatted for display). */
export interface ConversationListItem {
  /** Order UUID — conversations are keyed by order. */
  id: string;
  patientName: string;
  /** Display order number. */
  orderId: string;
  orderType: 'Prescription' | 'OTC Pickup';
  orderStatus: string;
  itemsSummary: string;
  lastMessage: string | null;
  lastMessageTime: string;
  unreadCount: number;
}

export interface ConversationListProps<T extends ConversationListItem> {
  conversations: T[];
  loading?: boolean;
  error?: string | null;
  onSelect: (id: string) => void;
  /** Open the conversation with its prescription photo shown first. */
  onOpenPhoto: (id: string) => void;
  isDispute?: (conversation: T) => boolean;
  /** Thumbnail URL for the row (prescription or latest photo), if any. */
  previewImage?: (conversation: T) => string | null | undefined;
  loadingText?: string;
  emptyTitle?: string;
  emptyText?: string;
}

/** Full-width one-line consultation inbox used by the pharmacy portal (and admin web). */
export function ConversationList<T extends ConversationListItem>({
  conversations,
  loading = false,
  error = null,
  onSelect,
  onOpenPhoto,
  isDispute = () => false,
  previewImage = () => null,
  loadingText = 'Loading consultations queue...',
  emptyTitle = 'No consultations match your filter',
  emptyText = 'When patients message regarding prescriptions, they will appear here.',
}: ConversationListProps<T>) {
  return (
    <>
      {/* List of 1-Line Consultations across full screen */}
      {error && (
        <div className="p-3 rounded-2xl text-xs font-semibold bg-rose-50 dark:bg-rose-950/40 text-rose-600 dark:text-rose-400 border border-rose-200 dark:border-rose-900/40">
          {error}
        </div>
      )}

      {loading ? (
        <div className="py-20 text-center text-xs text-slate-400 space-y-2.5">
          <Loader2 size={28} className="mx-auto text-teal-600 animate-spin" />
          <p className="text-xs font-medium">{loadingText}</p>
        </div>
      ) : conversations.length === 0 ? (
        <div className="py-20 text-center text-xs text-slate-400 space-y-2">
          <MessageSquare size={32} className="mx-auto text-slate-300 dark:text-slate-600" />
          <p className="font-heading font-black text-sm text-[var(--text-primary)]">
            {emptyTitle}
          </p>
          <p className="text-xs text-[var(--text-muted)]">
            {emptyText}
          </p>
        </div>
      ) : (
        <div className="divide-y divide-[var(--border-subtle)] border rounded-2xl overflow-hidden shadow-2xs" style={{ borderColor: 'var(--border-default)' }}>
          {conversations.map((conv) => {
            const isUnread = conv.unreadCount > 0;
            const disputed = isDispute(conv);
            const previewImg = previewImage(conv);

            return (
              <div
                key={conv.id}
                onClick={() => onSelect(conv.id)}
                className={`p-3.5 transition-all cursor-pointer group flex items-center justify-between gap-3.5 select-none ${
                  isUnread
                    ? 'bg-teal-50/40 dark:bg-teal-950/20 hover:bg-teal-50/70 dark:hover:bg-teal-950/40'
                    : 'hover:bg-slate-50 dark:hover:bg-slate-800/40 bg-[var(--bg-surface)]'
                }`}
              >
                {/* Left: Patient Avatar */}
                <div className="flex items-center gap-3.5 min-w-0 flex-1">
                  <div className="relative shrink-0">
                    <div
                      className={`w-10 h-10 rounded-full flex items-center justify-center font-heading font-black text-xs text-white shadow-xs ${
                        disputed
                          ? 'bg-rose-600'
                          : conv.orderStatus === 'Quotes'
                          ? 'bg-[#6B4473]'
                          : conv.orderStatus === 'Packing'
                          ? 'bg-[#1D6F72]'
                          : 'bg-[#28704A]'
                      }`}
                    >
                      {conv.patientName
                        .split(' ')
                        .map((n) => n[0])
                        .join('')
                        .slice(0, 2)}
                    </div>
                    {isUnread && (
                      <span className="absolute -top-0.5 -right-0.5 w-3 h-3 bg-teal-500 rounded-full border-2 border-[var(--bg-surface)] shadow-xs" />
                    )}
                  </div>

                  {/* Middle: Name, Order Badge, Type, Preview text */}
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span
                        className={`text-sm truncate font-heading ${
                          isUnread ? 'font-black text-slate-900 dark:text-white' : 'font-bold text-slate-700 dark:text-slate-200'
                        }`}
                      >
                        {conv.patientName}
                      </span>
                      <span
                        className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded border shrink-0"
                        style={{
                          background: 'var(--bg-surface-raised)',
                          color: 'var(--brand-text)',
                          borderColor: 'var(--border-default)',
                        }}
                      >
                        {conv.orderId}
                      </span>
                      <span className="text-[11px] text-slate-400 font-medium truncate hidden md:inline">
                        · {conv.orderType} ({conv.itemsSummary})
                      </span>
                    </div>

                    <div className="flex items-center gap-2 mt-0.5">
                      <p
                        className={`text-xs truncate flex-1 leading-normal ${
                          isUnread
                            ? 'font-bold text-slate-900 dark:text-slate-100'
                            : 'text-slate-500 dark:text-slate-400'
                        }`}
                      >
                        {conv.lastMessage || (conv.orderType === 'Prescription' ? 'Prescription uploaded — awaiting pharmacist response' : 'Order consultation')}
                      </p>
                    </div>
                  </div>
                </div>

                {/* Right: Quick Image Thumbnail + Status + Time + Count (fixed-width columns for perfect alignment) */}
                <div className="flex items-center gap-3 shrink-0">
                  {/* Direct Image Preview Thumbnail (Opens split-view with photo on left side!) */}
                  <div className="w-9 h-9 shrink-0 flex items-center justify-center">
                    {previewImg ? (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onOpenPhoto(conv.id);
                        }}
                        className="relative w-9 h-9 rounded-xl overflow-hidden border border-teal-500/40 hover:border-teal-600 hover:scale-105 transition-all shadow-2xs group/thumb cursor-pointer bg-teal-50 dark:bg-teal-950/40 flex items-center justify-center"
                        title="Open photo in left panel"
                      >
                        <img
                          src={previewImg}
                          alt="Rx thumbnail"
                          className="w-full h-full object-cover"
                        />
                        <div className="absolute inset-0 bg-black/40 opacity-0 group-hover/thumb:opacity-100 transition-opacity flex items-center justify-center text-white">
                          <Eye size={13} />
                        </div>
                      </button>
                    ) : (
                      <div
                        className="w-9 h-9 rounded-xl border border-dashed border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-900/30 flex items-center justify-center text-slate-300 dark:text-slate-600"
                        title={conv.orderType === 'OTC Pickup' ? 'OTC Order (No prescription photo)' : 'No photo attached'}
                      >
                        <Package size={13} />
                      </div>
                    )}
                  </div>

                  <span
                    className="text-[10px] font-extrabold px-2 py-0.5 rounded-full border shrink-0 w-[78px] text-center inline-block"
                    style={{
                      background: disputed ? 'rgba(239, 68, 68, 0.12)' : 'var(--brand-glass)',
                      color: disputed ? '#EF4444' : 'var(--brand-text)',
                      borderColor: disputed ? 'rgba(239, 68, 68, 0.25)' : 'var(--brand-ring)',
                    }}
                  >
                    {conv.orderStatus}
                  </span>

                  <span className="text-[11px] text-slate-400 font-medium shrink-0 w-14 text-right">
                    {conv.lastMessageTime}
                  </span>

                  <div className="w-12 flex items-center justify-end shrink-0">
                    {conv.unreadCount > 0 ? (
                      <span className="text-[10px] font-heading font-black rounded-full h-5 min-w-[20px] px-1.5 flex items-center justify-center shrink-0 bg-[#1D6F72] text-white shadow-2xs">
                        {conv.unreadCount} new
                      </span>
                    ) : (
                      <ChevronRight size={15} className="text-slate-300 dark:text-slate-600 group-hover:text-teal-600 group-hover:translate-x-0.5 transition-all" />
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </>
  );
}
