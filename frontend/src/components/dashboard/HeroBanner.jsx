// frontend/src/components/dashboard/HeroBanner.jsx
import React from 'react';
import { useApp } from '../../context/AppContext';
import { Power, Wifi, ShieldX, Radio } from 'lucide-react';

export function HeroBanner() {
  const { routerData, toggleAllWifi } = useApp();
  const devices = Array.isArray(routerData?.devices) ? routerData.devices : [];
  const connectedCount = devices.filter((d) => !d.is_blocked).length;
  const blockedCount = routerData?.blocked_count !== undefined
    ? routerData.blocked_count
    : devices.filter((d) => d.is_blocked).length;
  const wifi24Active = routerData?.wifi_2g?.enabled ?? true;
  const wifi5Active = routerData?.wifi_5g?.enabled ?? true;
  const wifiEnabled = wifi24Active || wifi5Active;

  return (
    <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-slate-900 via-slate-900/90 to-slate-950 border border-slate-800/80 p-6 sm:p-8 shadow-2xl">
      {/* Background glow effects */}
      <div className="absolute top-0 right-0 w-96 h-96 bg-sky-500/10 rounded-full blur-3xl pointer-events-none -mr-20 -mt-20" />
      <div className="absolute bottom-0 left-1/3 w-80 h-80 bg-indigo-500/10 rounded-full blur-3xl pointer-events-none" />

      <div className="relative z-10 flex flex-col lg:flex-row lg:items-center justify-between gap-6 pb-6 border-b border-slate-800/80">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider bg-emerald-500/10 text-emerald-400 border border-emerald-500/25 mb-3">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            <span>{wifiEnabled ? 'WI-FI RUMAH AKTIF' : 'WI-FI RUMAH DIMATIKAN'}</span>
          </div>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Kontrol Wi-Fi Dari Cloud VPS
          </h2>
          <p className="text-xs sm:text-sm text-slate-400 mt-1 max-w-xl leading-relaxed">
            Kendalikan siapa saja yang boleh menggunakan Wi-Fi di rumah Anda secara <i>real-time</i> dari mana saja melalui HP / Browser.
          </p>
        </div>

        {/* Master Wi-Fi Panic Switch */}
        <button
          onClick={toggleAllWifi}
          className={`px-5 py-3.5 rounded-2xl font-bold text-xs sm:text-sm transition flex items-center justify-center gap-2.5 shadow-xl active:scale-95 ${
            wifiEnabled
              ? 'bg-rose-600 hover:bg-rose-500 text-white shadow-rose-600/30'
              : 'bg-emerald-600 hover:bg-emerald-500 text-white shadow-emerald-600/30'
          }`}
        >
          <Power className="w-4 h-4" />
          <span>{wifiEnabled ? 'Matikan Semua Wi-Fi' : 'Nyalakan Semua Wi-Fi'}</span>
        </button>
      </div>

      {/* 4 Metric Columns */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-6">
        <div className="p-4 rounded-2xl bg-slate-950/60 border border-slate-800/80">
          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
            Perangkat Terhubung
          </span>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-black text-white">{connectedCount}</span>
            <span className="text-xs text-slate-400">Unit</span>
          </div>
        </div>

        <div className="p-4 rounded-2xl bg-slate-950/60 border border-slate-800/80">
          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
            Perangkat Diblokir
          </span>
          <div className="flex items-baseline gap-2">
            <span className={`text-2xl font-black ${blockedCount > 0 ? 'text-rose-400' : 'text-slate-300'}`}>
              {blockedCount}
            </span>
            <span className="text-xs text-slate-400">Unit</span>
          </div>
        </div>

        <div className="p-4 rounded-2xl bg-slate-950/60 border border-slate-800/80">
          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
            Wi-Fi 2.4 GHz
          </span>
          <span className={`text-base font-bold ${wifi24Active ? 'text-emerald-400' : 'text-slate-500'}`}>
            {wifi24Active ? 'Aktif' : 'Mati'}
          </span>
        </div>

        <div className="p-4 rounded-2xl bg-slate-950/60 border border-slate-800/80">
          <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
            Wi-Fi 5 GHz
          </span>
          <span className={`text-base font-bold ${wifi5Active ? 'text-emerald-400' : 'text-slate-500'}`}>
            {wifi5Active ? 'Aktif' : 'Mati'}
          </span>
        </div>
      </div>
    </div>
  );
}
