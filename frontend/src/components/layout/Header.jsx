// frontend/src/components/layout/Header.jsx
import React from 'react';
import { useApp } from '../../context/AppContext';
import { Wifi, RotateCw, UserCheck, LogOut, Ticket, LayoutGrid } from 'lucide-react';

export function Header() {
  const { routerData, isLoading, refreshData, setActiveModal, currentUser, handleLogout } = useApp();
  const agentOnline = routerData?.agent_online ?? false;
  const username = currentUser?.name || currentUser?.username || 'Josa Pratama';

  return (
    <header className="sticky top-0 z-40 bg-slate-950/80 backdrop-blur-xl border-b border-slate-800/80 px-4 sm:px-8 py-3.5">
      <div className="max-w-7xl mx-auto flex items-center justify-between gap-4">
        {/* Left: Branding & Connection Status */}
        <div className="flex items-center gap-3.5">
          <div className="w-10 h-10 rounded-2xl bg-gradient-to-tr from-sky-600 to-indigo-500 flex items-center justify-center shadow-lg shadow-sky-500/20 text-white shrink-0">
            <Wifi className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-sm sm:text-base font-extrabold text-white tracking-tight">
                Huawei Cloud Wi-Fi
              </h1>
              <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-semibold border ${
                agentOnline
                  ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                  : 'bg-rose-500/10 text-rose-400 border-rose-500/30'
              }`}>
                <span className={`w-1.5 h-1.5 rounded-full ${agentOnline ? 'bg-emerald-400 animate-pulse' : 'bg-rose-400'}`} />
                {agentOnline ? 'HOME AGENT ONLINE' : 'AGENT TERPUTUS'}
              </span>
            </div>
            <p className="text-[11px] text-slate-400 hidden sm:block">
              HG8145V5 • Enterprise Cloud Network & Dual-ISP Hub
            </p>
          </div>
        </div>

        {/* Right: Actions, Identity & Logout */}
        <div className="flex items-center gap-2 sm:gap-3">
          <div className="hidden md:flex items-center gap-2 px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-800 text-xs font-medium text-slate-300">
            <UserCheck className="w-3.5 h-3.5 text-sky-400" />
            <span>{username}</span>
            <span className="text-[10px] font-bold px-1.5 py-0.2 rounded bg-amber-500/20 text-amber-400 border border-amber-500/30">
              ADMIN
            </span>
          </div>

          <button
            onClick={() => setActiveModal('allTools')}
            className="px-3 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 hover:text-white font-bold text-xs transition flex items-center gap-1.5"
            title="Buka semua alat"
          >
            <LayoutGrid className="w-3.5 h-3.5 text-sky-400" />
            <span className="hidden sm:inline">Menu Alat</span>
          </button>

          <button
            onClick={refreshData}
            disabled={isLoading}
            className="p-2 sm:px-3 sm:py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 hover:text-white transition flex items-center gap-1.5 text-xs font-semibold"
            title="Refresh Data Router"
          >
            <RotateCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin text-sky-400' : ''}`} />
            <span className="hidden sm:inline">Refresh</span>
          </button>

          <button
            onClick={() => setActiveModal('voucher')}
            className="px-3 py-2 rounded-xl bg-amber-500/10 hover:bg-amber-500/20 border border-amber-500/30 text-amber-400 font-bold text-xs transition flex items-center gap-1.5"
          >
            <Ticket className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Voucher Tamu</span>
          </button>

          <button
            onClick={handleLogout}
            className="p-2 sm:px-3 sm:py-2 rounded-xl bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/30 text-rose-400 font-semibold text-xs transition flex items-center gap-1.5"
            title="Keluar dari sesi admin"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Keluar</span>
          </button>
        </div>
      </div>
    </header>
  );
}
