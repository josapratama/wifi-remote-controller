// frontend/src/components/common/ToastContainer.jsx
import React from 'react';
import { useApp } from '../../context/AppContext';
import { CheckCircle2, AlertCircle, Info, X } from 'lucide-react';

export function ToastContainer() {
  const { toasts, removeToast } = useApp();

  if (!toasts || toasts.length === 0) return null;

  return (
    <div className="fixed bottom-5 right-5 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none px-4 sm:px-0">
      {toasts.map((toast) => {
        const isSuccess = toast.type === 'success' || toast.type === 'emerald';
        const isError = toast.type === 'error' || toast.type === 'danger' || toast.type === 'rose';
        const isWarning = toast.type === 'warning' || toast.type === 'amber';

        let bg = 'bg-slate-900/90 border-slate-700/80 text-slate-100 shadow-slate-950/50';
        let icon = <Info className="w-4 h-4 text-sky-400 shrink-0" />;

        if (isSuccess) {
          bg = 'bg-emerald-950/90 border-emerald-500/40 text-emerald-100 shadow-emerald-950/50';
          icon = <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />;
        } else if (isError) {
          bg = 'bg-rose-950/90 border-rose-500/40 text-rose-100 shadow-rose-950/50';
          icon = <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />;
        } else if (isWarning) {
          bg = 'bg-amber-950/90 border-amber-500/40 text-amber-100 shadow-amber-950/50';
          icon = <AlertCircle className="w-4 h-4 text-amber-400 shrink-0" />;
        }

        return (
          <div
            key={toast.id}
            className={`pointer-events-auto flex items-center justify-between gap-3 p-3.5 rounded-2xl border backdrop-blur-md shadow-xl text-xs font-medium animate-in fade-in slide-in-from-bottom-2 duration-200 ${bg}`}
          >
            <div className="flex items-center gap-2.5 overflow-hidden">
              {icon}
              <span className="truncate">{toast.message}</span>
            </div>
            <button
              onClick={() => removeToast(toast.id)}
              className="text-slate-400 hover:text-white transition p-1 rounded-lg shrink-0"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
