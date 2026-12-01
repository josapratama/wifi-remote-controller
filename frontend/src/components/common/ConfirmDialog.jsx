// frontend/src/components/common/ConfirmDialog.jsx
import React from 'react';
import { useApp } from '../../context/AppContext';
import { AlertTriangle, ShieldAlert, CheckCircle2, X } from 'lucide-react';

export function ConfirmDialog() {
  const { confirmState, resolveConfirm } = useApp();

  if (!confirmState) return null;

  const {
    title = 'Konfirmasi Tindakan',
    message = 'Apakah Anda yakin ingin melanjutkan?',
    confirmText = 'Lanjutkan',
    cancelText = 'Batal',
    variant = 'warning' // 'danger' | 'warning' | 'info' | 'success'
  } = confirmState;

  const styles = {
    danger: {
      iconBg: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
      btn: 'bg-rose-600 hover:bg-rose-500 shadow-rose-600/30',
      icon: <ShieldAlert className="w-5 h-5" />
    },
    warning: {
      iconBg: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
      btn: 'bg-amber-600 hover:bg-amber-500 shadow-amber-600/30',
      icon: <AlertTriangle className="w-5 h-5" />
    },
    success: {
      iconBg: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
      btn: 'bg-emerald-600 hover:bg-emerald-500 shadow-emerald-600/30',
      icon: <CheckCircle2 className="w-5 h-5" />
    },
    info: {
      iconBg: 'bg-sky-500/15 text-sky-400 border-sky-500/30',
      btn: 'bg-sky-600 hover:bg-sky-500 shadow-sky-600/30',
      icon: <AlertTriangle className="w-5 h-5" />
    }
  }[variant] || {
    iconBg: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
    btn: 'bg-amber-600 hover:bg-amber-500 shadow-amber-600/30',
    icon: <AlertTriangle className="w-5 h-5" />
  };

  return (
    <div
      className="fixed inset-0 z-[70] flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-md animate-in fade-in duration-150"
      onClick={() => resolveConfirm(false)}
    >
      <div
        className="w-full max-w-md rounded-3xl bg-slate-900 border border-slate-800 shadow-2xl p-6 space-y-5 animate-in zoom-in-95 duration-150"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className={`w-10 h-10 rounded-2xl border flex items-center justify-center shrink-0 ${styles.iconBg}`}>
              {styles.icon}
            </div>
            <div>
              <h3 className="text-sm sm:text-base font-extrabold text-white">{title}</h3>
              <p className="text-xs text-slate-400 mt-1 leading-relaxed">{message}</p>
            </div>
          </div>
          <button
            onClick={() => resolveConfirm(false)}
            className="p-1.5 rounded-xl text-slate-500 hover:text-white hover:bg-slate-800 transition shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-slate-800/80">
          <button
            type="button"
            onClick={() => resolveConfirm(false)}
            className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-bold transition"
          >
            {cancelText}
          </button>
          <button
            type="button"
            onClick={() => resolveConfirm(true)}
            className={`px-4 py-2 rounded-xl text-white text-xs font-bold transition shadow-lg active:scale-95 ${styles.btn}`}
          >
            {confirmText}
          </button>
        </div>
      </div>
    </div>
  );
}
