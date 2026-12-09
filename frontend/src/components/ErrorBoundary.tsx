"use client";

import React, { Component, ErrorInfo, ReactNode } from "react";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  public state: ErrorBoundaryState = {
    hasError: false,
    error: null,
  };

  public static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error("Component Error caught by boundary:", error, errorInfo);
  }

  public render() {
    if (this.state.hasError) {
      return (
        <div className="fixed inset-0 z-[200] flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="bg-slate-900 border border-rose-500/40 rounded-2xl p-6 max-w-lg w-full text-white space-y-4 shadow-2xl">
            <h3 className="text-rose-400 font-bold text-lg flex items-center gap-2">
              <span>⚠️</span> Component Render Error
            </h3>
            <p className="text-xs text-slate-300 font-mono bg-black/50 p-3 rounded-lg overflow-x-auto whitespace-pre-wrap">
              {this.state.error?.message || "Unknown error"}
              {"\n"}
              {this.state.error?.stack?.split("\n").slice(0, 4).join("\n")}
            </p>
            <div className="flex gap-2 justify-end">
              <button
                type="button"
                onClick={() => this.setState({ hasError: false, error: null })}
                className="px-4 py-2 text-xs font-bold bg-slate-700 hover:bg-slate-600 rounded-lg cursor-pointer"
              >
                Dismiss
              </button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
