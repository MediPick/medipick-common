'use client';

import React, { useState, useRef, useEffect, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { ChevronDown, Check, Search } from 'lucide-react';

export interface CustomSelectOption {
  value: string;
  label: string;
  icon?: React.ReactNode;
  description?: string;
}

export interface CustomSelectProps {
  value: string;
  onChange: (value: string) => void;
  options: CustomSelectOption[];
  label?: string;
  placeholder?: string;
  disabled?: boolean;
  searchable?: boolean;
  searchMatch?: 'contains' | 'prefix';
  searchPlaceholder?: string;
  className?: string;
  buttonClassName?: string;
  dropUp?: boolean;
  forceDropDown?: boolean;
  size?: 'sm' | 'md';
}

const getApproxMenuHeight = (optionCount: number, searchable: boolean) => {
  const optionHeight = Math.min(optionCount, 6) * 42;
  return searchable
    ? Math.min(312, Math.max(156, optionHeight + 56))
    : Math.min(260, Math.max(120, optionHeight + 16));
};

export const CustomSelect: React.FC<CustomSelectProps> = ({
  value,
  onChange,
  options,
  label,
  placeholder = 'Select option...',
  disabled = false,
  searchable = false,
  searchMatch = 'contains',
  searchPlaceholder = 'Search options...',
  className = '',
  buttonClassName = '',
  dropUp = false,
  forceDropDown = false,
  size = 'md',
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [popoverCoords, setPopoverCoords] = useState<{
    top?: number;
    bottom?: number;
    left: number;
    width: number;
    maxHeight: number;
  } | null>(null);

  const containerRef = useRef<HTMLDivElement>(null);
  const popoverRef = useRef<HTMLDivElement>(null);

  const selectedOption = options.find((o) => o.value === value);
  const searchTerm = searchQuery.trim().toLocaleLowerCase();
  const visibleOptions = searchable && searchTerm
    ? options.filter((option) => {
        const label = option.label.toLocaleLowerCase();
        return searchMatch === 'prefix'
          ? label.startsWith(searchTerm)
          : `${label} ${option.description ?? ''}`.toLocaleLowerCase().includes(searchTerm);
      })
    : options;

  useEffect(() => {
    setMounted(true);
  }, []);

  const calculatePosition = useCallback(() => {
    if (!containerRef.current) return;
    const rect = containerRef.current.getBoundingClientRect();
    const approxMenuHeight = getApproxMenuHeight(options.length, searchable);
    const spaceBelow = window.innerHeight - rect.bottom - 12;

    const maxHeight = Math.max(120, Math.min(approxMenuHeight, Math.max(spaceBelow - 6, 160)));

    const targetMinWidth = size === 'sm' ? Math.max(rect.width, 156) : Math.max(rect.width, 220);
    const left = Math.max(8, Math.min(rect.left, window.innerWidth - targetMinWidth - 8));

    setPopoverCoords({
      top: rect.bottom + 6,
      left,
      width: rect.width,
      maxHeight,
    });
  }, [options.length, searchable, size]);

  const toggleDropdown = () => {
    if (disabled) return;
    if (!isOpen) {
      if (containerRef.current) {
        const rect = containerRef.current.getBoundingClientRect();
        const approxMenuHeight = getApproxMenuHeight(options.length, searchable);
        if (window.innerHeight - rect.bottom < approxMenuHeight + 16) {
          containerRef.current.scrollIntoView({ block: 'center', behavior: 'smooth' });
        }
      }
      calculatePosition();
    }
    setIsOpen((prev) => !prev);
  };

  useEffect(() => {
    if (!isOpen) return;
    calculatePosition();

    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (containerRef.current && containerRef.current.contains(target)) return;
      if (popoverRef.current && popoverRef.current.contains(target)) return;
      setIsOpen(false);
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setIsOpen(false);
    };

    const handleScrollOrResize = () => {
      calculatePosition();
    };

    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    window.addEventListener('resize', handleScrollOrResize);
    window.addEventListener('scroll', handleScrollOrResize, true);

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('resize', handleScrollOrResize);
      window.removeEventListener('scroll', handleScrollOrResize, true);
    };
  }, [isOpen, calculatePosition]);

  useEffect(() => {
    if (!isOpen) {
      setSearchQuery('');
      return;
    }
    const raf = requestAnimationFrame(() => {
      const el = popoverRef.current?.querySelector<HTMLElement>('[data-selected="true"]');
      el?.scrollIntoView({ block: 'center' });
    });
    return () => cancelAnimationFrame(raf);
  }, [isOpen]);

  const handleSelect = (val: string) => {
    onChange(val);
    setIsOpen(false);
  };

  const isCompact = size === 'sm';

  return (
    <div ref={containerRef} className={`relative text-xs w-full ${className}`}>
      {label && (
        <label className="block mb-1.5 font-bold text-slate-800 dark:text-slate-200">
          {label}
        </label>
      )}

      {/* Button Trigger */}
      <button
        type="button"
        disabled={disabled}
        onClick={toggleDropdown}
        className={`w-full flex items-center justify-between ${
          isCompact ? 'px-3 py-1.5 rounded-lg' : 'px-3.5 py-2.5 rounded-xl'
        } border bg-white dark:bg-slate-900 cursor-pointer text-left transition-all select-none shadow-2xs ${
          isOpen
            ? 'ring-2 ring-teal-500/30 border-teal-500 bg-teal-50/10'
            : 'hover:border-teal-500/50 hover:bg-slate-50/50 dark:hover:bg-slate-800/50'
        } ${disabled ? 'opacity-50 cursor-not-allowed bg-slate-100 dark:bg-slate-800' : ''} ${buttonClassName}`}
        style={{ borderColor: isOpen ? '#0D9488' : 'var(--border-subtle)' }}
        aria-haspopup="listbox"
        aria-expanded={isOpen}
      >
        <div className="flex items-center gap-2 min-w-0 flex-1">
          {selectedOption?.icon && (
            <span className="shrink-0 text-teal-600 dark:text-teal-400">
              {selectedOption.icon}
            </span>
          )}
          <span
            className={`truncate font-semibold ${
              selectedOption ? 'text-slate-900 dark:text-slate-100' : 'text-slate-400 dark:text-slate-500 font-normal'
            }`}
          >
            {selectedOption ? selectedOption.label : placeholder}
          </span>
        </div>

        <ChevronDown
          size={isCompact ? 13 : 15}
          className={`shrink-0 ml-2 text-slate-400 transition-transform duration-200 ${
            isOpen ? 'rotate-180 text-teal-600 dark:text-teal-400' : ''
          }`}
        />
      </button>

      {/* Portal Popover Menu */}
      {isOpen && mounted && popoverCoords && createPortal(
        <div
          ref={popoverRef}
          style={{
            position: 'fixed',
            ...(popoverCoords.top !== undefined ? { top: popoverCoords.top } : {}),
            ...(popoverCoords.bottom !== undefined ? { bottom: popoverCoords.bottom } : {}),
            left: popoverCoords.left,
            minWidth: isCompact ? Math.max(popoverCoords.width, 156) : Math.max(popoverCoords.width, 250),
            maxWidth: 'min(92vw, 380px)',
            maxHeight: popoverCoords.maxHeight,
            display: 'flex',
            flexDirection: 'column',
            overflow: 'hidden',
            zIndex: 99999,
            borderColor: 'var(--border-subtle)',
            backdropFilter: 'blur(16px)',
          }}
          className="rounded-2xl shadow-2xl border bg-white dark:bg-slate-900 animate-fade-in select-none"
        >
          {searchable && (
            <label className="flex items-center gap-2 px-3 py-2 border-b border-slate-100 dark:border-slate-800 shrink-0">
              <Search size={14} className="shrink-0 text-slate-400" />
              <input
                autoFocus
                type="search"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                placeholder={searchPlaceholder}
                aria-label={searchPlaceholder}
                className="w-full bg-transparent outline-none text-xs text-slate-800 dark:text-slate-100 placeholder:text-slate-400"
              />
            </label>
          )}
          {visibleOptions.length === 0 ? (
            <div className="p-3 text-center text-slate-400 text-xs">
              {options.length === 0 ? 'No options available' : 'No matching options'}
            </div>
          ) : (
            <div role="listbox" className="p-1.5 flex-1 min-h-0 overflow-y-auto">
            {visibleOptions.map((opt) => {
              const isSelected = opt.value === value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  data-selected={isSelected ? 'true' : undefined}
                  onClick={() => handleSelect(opt.value)}
                  className={`w-full flex items-center justify-between px-3 ${isCompact ? 'py-1.5' : 'py-2.5'} rounded-xl text-left text-xs transition-all cursor-pointer my-0.5 ${
                    isSelected
                      ? 'bg-teal-50 dark:bg-teal-950/60 text-teal-800 dark:text-teal-200 font-bold'
                      : 'hover:bg-slate-100/80 dark:hover:bg-slate-800/80 text-slate-700 dark:text-slate-300 font-medium'
                  }`}
                >
                  <div className="flex items-center gap-2 min-w-0 flex-1">
                    {opt.icon && <span className="shrink-0">{opt.icon}</span>}
                    <div className="min-w-0">
                      <span className="block leading-snug">{opt.label}</span>
                      {opt.description && (
                        <span className="text-[10px] text-slate-400 dark:text-slate-500 block leading-snug font-normal mt-0.5">
                          {opt.description}
                        </span>
                      )}
                    </div>
                  </div>

                  {isSelected && (
                    <Check size={14} className="shrink-0 ml-2 text-teal-600 dark:text-teal-400" />
                  )}
                </button>
              );
            })}
            </div>
          )}
        </div>,
        document.body
      )}
    </div>
  );
};
