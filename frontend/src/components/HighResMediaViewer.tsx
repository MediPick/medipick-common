"use client";

import React, { useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { ChevronLeft, ChevronRight, X, ZoomIn, ZoomOut } from 'lucide-react';

export interface HighResMediaViewerProps {
  isOpen: boolean;
  images: string[];
  onClose: () => void;
  title?: string;
  pageIndex?: number;
  onPageChange?: (nextIndex: number) => void;
  zoomLevel?: number;
  onZoomChange?: (updater: number | ((prev: number) => number)) => void;
  rotation?: number;
  onResetView?: () => void;
}

/**
 * Fullscreen High-Resolution Document & Image Viewer shared across web portals
 * (Pharmacy Portal Rx inspection and Admin Portal license/catalog verification).
 */
export const HighResMediaViewer: React.FC<HighResMediaViewerProps> = ({
  isOpen,
  images,
  onClose,
  title = 'High-Resolution Viewer',
  pageIndex: controlledPage,
  onPageChange,
  zoomLevel: controlledZoom,
  onZoomChange,
  rotation: controlledRotation = 0,
  onResetView,
}) => {
  const [mounted, setMounted] = useState(false);
  const [localPage, setLocalPage] = useState(0);
  const [localZoom, setLocalZoom] = useState(1);
  const [localRotation, setLocalRotation] = useState(0);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    if (controlledPage === undefined) setLocalPage(0);
    if (controlledZoom === undefined) setLocalZoom(1);
    if (!onResetView) setLocalRotation(0);
  }, [isOpen, images.length, controlledPage, controlledZoom, onResetView]);

  const activePage = controlledPage ?? localPage;
  const activeZoom = controlledZoom ?? localZoom;
  const activeRotation = onResetView ? controlledRotation : localRotation;

  const setPage = (next: number) => {
    const wrapped = images.length > 0 ? ((next % images.length) + images.length) % images.length : 0;
    if (onPageChange) onPageChange(wrapped);
    else setLocalPage(wrapped);
  };

  const updateZoom = (updater: number | ((prev: number) => number)) => {
    if (onZoomChange) onZoomChange(updater);
    else setLocalZoom(updater);
  };

  const handleReset = () => {
    if (onResetView) {
      onResetView();
    } else {
      setLocalZoom(1);
      setLocalRotation(0);
    }
  };

  useEffect(() => {
    if (!isOpen) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        onClose();
      } else if (images.length > 1 && e.key === 'ArrowLeft') {
        setPage(activePage - 1);
      } else if (images.length > 1 && e.key === 'ArrowRight') {
        setPage(activePage + 1);
      }
    };
    window.addEventListener('keydown', handleKey, true);
    return () => window.removeEventListener('keydown', handleKey, true);
  });

  if (!mounted || !isOpen || images.length === 0) return null;

  const currentImage = images[activePage] || images[0];

  return createPortal(
    <div
      className="fixed inset-0 z-[200] bg-black/95 flex flex-col justify-between p-4 backdrop-blur-md animate-fade-in"
      onClick={onClose}
    >
      {/* Top Bar */}
      <div className="flex items-center justify-between text-white z-30" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-3">
          <span className="font-heading font-black text-base text-white">{title}</span>
          <span className="text-xs bg-white/20 px-2.5 py-1 rounded-full font-bold">
            Page {activePage + 1} of {images.length}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => updateZoom((z) => Math.max(0.8, Math.round((z - 0.3) * 10) / 10))}
            className="p-2 bg-white/10 hover:bg-white/20 rounded-xl cursor-pointer focus:outline-none"
            title="Zoom Out"
          >
            <ZoomOut size={18} />
          </button>
          <span className="text-xs font-mono font-bold px-2">{Math.round(activeZoom * 100)}%</span>
          <button
            type="button"
            onClick={() => updateZoom((z) => Math.min(3.5, Math.round((z + 0.3) * 10) / 10))}
            className="p-2 bg-white/10 hover:bg-white/20 rounded-xl cursor-pointer focus:outline-none"
            title="Zoom In"
          >
            <ZoomIn size={18} />
          </button>
          <button
            type="button"
            onClick={handleReset}
            className="p-2 bg-white/10 hover:bg-white/20 rounded-xl text-xs font-bold cursor-pointer focus:outline-none"
          >
            Reset
          </button>
          <button
            type="button"
            onClick={onClose}
            className="p-2 bg-rose-600/80 hover:bg-rose-600 text-white rounded-xl cursor-pointer ml-3 focus:outline-none"
            title="Close Lightbox (Esc)"
          >
            <X size={20} />
          </button>
        </div>
      </div>

      {/* Fullscreen Canvas */}
      <div className="relative flex-1 flex items-center justify-center overflow-hidden my-4" onClick={(e) => e.stopPropagation()}>
        {currentImage && (
          <img
            src={currentImage}
            alt={`${title} Page ${activePage + 1}`}
            style={{
              transform: `scale(${activeZoom}) rotate(${activeRotation}deg)`,
              transition: 'transform 0.2s ease-out',
              maxHeight: '82vh',
              maxWidth: '90vw',
            }}
            className="object-contain cursor-zoom-in active:cursor-grabbing select-none shadow-2xl rounded-lg"
            onClick={() => updateZoom((z) => (z === 1 ? 1.8 : 1))}
          />
        )}

        {images.length > 1 && (
          <>
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setPage(activePage - 1);
              }}
              className="absolute left-6 top-1/2 -translate-y-1/2 w-12 h-12 rounded-full bg-white/20 hover:bg-white/30 text-white flex items-center justify-center transition-all cursor-pointer shadow-2xl active:scale-95 focus:outline-none"
              title="Previous Page"
            >
              <ChevronLeft size={30} />
            </button>
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setPage(activePage + 1);
              }}
              className="absolute right-6 top-1/2 -translate-y-1/2 w-12 h-12 rounded-full bg-white/20 hover:bg-white/30 text-white flex items-center justify-center transition-all cursor-pointer shadow-2xl active:scale-95 focus:outline-none"
              title="Next Page"
            >
              <ChevronRight size={30} />
            </button>
          </>
        )}
      </div>

      {/* Bottom Thumbnails */}
      {images.length > 1 && (
        <div className="flex items-center justify-center gap-3 z-30" onClick={(e) => e.stopPropagation()}>
          {images.map((img, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => setPage(idx)}
              className={`w-14 h-16 rounded-lg overflow-hidden border-2 transition-all cursor-pointer focus:outline-none ${
                idx === activePage ? 'border-[#C7E36B] scale-105 shadow-lg' : 'border-white/30 opacity-60 hover:opacity-100'
              }`}
            >
              <img src={img} alt={`Thumb ${idx + 1}`} className="w-full h-full object-cover" />
            </button>
          ))}
        </div>
      )}
    </div>,
    document.body
  );
};
