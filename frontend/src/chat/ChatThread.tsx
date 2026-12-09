'use client';

import React from 'react';
import { Camera, Check, CheckCheck, Eye, Loader2, MessageSquare } from 'lucide-react';

/** A chat bubble as the portal shows it: `pharmacist` = staff side, `patient` = customer side. */
export interface ChatThreadMessage {
  id: string;
  sender: 'pharmacist' | 'patient' | 'system';
  text: string;
  time: string;
  isRead: boolean;
  imageUrl?: string;
  imageCaption?: string;
}

export interface ChatThreadProps<T extends ChatThreadMessage> {
  messages: T[];
  loading?: boolean;
  error?: string | null;
  /** Shown under "No messages in this consultation yet." */
  emptyHint?: string;
  /** Called when a photo inside a bubble is clicked. */
  onOpenImage?: (message: T) => void;
  /** Sentinel after the last message, for scroll-to-bottom. */
  endRef?: React.Ref<HTMLDivElement>;
}

/** Scrollable order-chat thread (system notes, staff and patient bubbles, read ticks, photos). */
export function ChatThread<T extends ChatThreadMessage>({
  messages,
  loading = false,
  error = null,
  emptyHint = '',
  onOpenImage,
  endRef,
}: ChatThreadProps<T>) {
  return (
    <>
      {/* Chat Messages Scroll Area */}
      <div
        className="flex-1 min-h-0 p-3 sm:p-4 overflow-y-auto space-y-3"
        style={{ background: 'var(--bg-app)' }}
      >
        {loading && messages.length === 0 && (
          <div className="flex items-center justify-center gap-2 py-10 text-xs" style={{ color: 'var(--text-muted)' }}>
            <Loader2 size={16} className="animate-spin text-teal-600" /> Loading messages…
          </div>
        )}
        {error && (
          <div className="p-3 rounded-2xl text-xs font-semibold" style={{ background: 'var(--error-bg)', color: 'var(--error-text)' }}>
            {error}
          </div>
        )}
        {!loading && !error && messages.length === 0 && (
          <div className="py-12 text-center text-xs space-y-1" style={{ color: 'var(--text-muted)' }}>
            <MessageSquare size={24} className="mx-auto text-slate-300 dark:text-slate-600" />
            <p className="font-bold">No messages in this consultation yet.</p>
            <p className="text-[11px]">{emptyHint}</p>
          </div>
        )}
        {messages.map((msg) => {
          if (msg.sender === 'system') {
            return (
              <div key={msg.id} className="flex flex-col items-center my-2">
                <div className="px-3 py-1 rounded-full text-[11px] font-medium bg-muted/60 text-muted-foreground border border-border/50 text-center max-w-md">
                  {msg.text}
                </div>
                {msg.time && (
                  <span className="text-[10px] text-muted-foreground mt-0.5">{msg.time}</span>
                )}
              </div>
            );
          }

          const isPharmacist = msg.sender === 'pharmacist';

          return (
            <div
              key={msg.id}
              className={`flex flex-col ${isPharmacist ? 'items-end' : 'items-start'}`}
            >
              <div
                className={`max-w-[85%] sm:max-w-md p-3 rounded-2xl text-xs leading-relaxed shadow-xs ${
                  isPharmacist ? 'rounded-br-xs text-white' : 'rounded-bl-xs border'
                }`}
                style={
                  isPharmacist
                    ? { background: 'var(--brand)' }
                    : {
                        background: 'var(--bg-surface)',
                        color: 'var(--text-primary)',
                        borderColor: 'var(--border-default)',
                      }
                }
              >
                {/* Photo Attachment inside bubble */}
                {msg.imageUrl && (
                  <div
                    className="mb-2 rounded-xl overflow-hidden border border-black/10 dark:border-white/10 group relative cursor-pointer"
                    onClick={() => onOpenImage?.(msg)}
                    title="Click to view photo in left panel"
                  >
                    <img
                      src={msg.imageUrl}
                      alt={msg.imageCaption || 'Attached photo'}
                      className="w-full max-h-48 sm:max-h-56 object-cover rounded-xl group-hover:scale-102 transition-transform duration-200"
                    />
                    <div className="absolute inset-0 bg-black/35 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center text-white gap-1.5 text-xs font-bold">
                      <Eye size={15} />
                      <span>View in Left Panel</span>
                    </div>
                    {msg.imageCaption && (
                      <div className="p-1.5 bg-black/60 text-white text-[10px] flex items-center gap-1 truncate">
                        <Camera size={11} className="shrink-0" />
                        <span className="truncate">{msg.imageCaption}</span>
                      </div>
                    )}
                  </div>
                )}

                {msg.text && <div>{msg.text}</div>}
              </div>
              <div className="flex items-center gap-1 mt-1 px-1">
                <span className="text-[10px]" style={{ color: 'var(--text-placeholder)' }}>{msg.time}</span>
                {isPharmacist &&
                  (msg.isRead ? (
                    <CheckCheck size={12} style={{ color: 'var(--brand-text)' }} />
                  ) : (
                    <Check size={12} style={{ color: 'var(--text-placeholder)' }} />
                  ))}
              </div>
            </div>
          );
        })}
        <div ref={endRef} />
      </div>
    </>
  );
}
