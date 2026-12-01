// frontend/src/components/dashboard/HeroBanner.jsx
import React from 'react';
import { useApp } from '../../context/AppContext';
import { Power, Wifi, Shield, Zap } from 'lucide-react';

export function HeroBanner() {
  const { routerData, toggleAllWifi, toggleWifiBand, toggleVipIsolation, toggleBoostMode } = useApp();
  const devices = Array.isArray(routerData?.devices) ? routerData.devices : [];
  const connectedCount = devices.filter((d) => !d.is_blocked).length;
  const blockedCount = routerData?.blocked_count !== undefined
    ? routerData.blocked_count
    : devices.filter((d) => d.is_blocked).length;
  const wifi24Active = routerData?.wifi_2g?.enabled ?? true;
  const wifi5Active = routerData?.wifi_5g?.enabled ?? true;
  const wifiEnabled = wifi24Active || wifi5Active;
  const vipActive = Boolean(routerData?.vip_isolation);
  const boostActive = Boolean(routerData?.boost_mode?.active);

  return (
    <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-slate-900 via-slate-900/90 to-slate-950 border border-slate-800/80 p-6 sm:p-8 shadow-2xl">
      {/* Background glow effects */}
      <div className="absolute top-0 right-0 w-96 h-96 bg-sky-500/10 rounded-full blur-3xl pointer-events-none -mr-20 -mt-20" />
      <div className="absolute bottom-0 left-1/3 w-80 h-80 bg-indigo-500/10 rounded-full blur-3xl pointer-events-none" />

      <div className="relative z-10 flex flex-col lg:flex-row lg:items-center justify-between gap-6 pb-6 border-b border-slate-800/80">
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-3">
            <div className={`inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider border ${
              wifiEnabled
                ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/25'
                : 'bg-rose-500/10 text-rose-400 border-rose-500/25'
            }`}>
              <span className={`w-2 h-2 rounded-full ${wifiEnabled ? 'bg-emerald-400 animate-pulse' : 'bg-rose-400'}`} />
              <span>{wifiEnabled ? 'WI-FI RUMAH AKTIF' : 'WI-FI RUMAH DIMATIKAN'}</span>
            </div>

            {vipActive && (
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-bold uppercase bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
                <Shield className="w-3 h-3" /> VIP Keluarga Aktif
              </span>
            )}

            {boostActive && (
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[10px] font-bold uppercase bg-amber-500/15 text-amber-300 border border-amber-500/30">
                <Zap className="w-3 h-3" /> Gaming Boost Aktif
              </span>
            )}
          </div>

          <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Kontrol Wi-Fi Dari Cloud VPS
          </h2>
          <p className="text-xs sm:text-sm text-slate-400 mt-1 max-w-xl leading-relaxed">
            Kendalikan siapa saja yang boleh menggunakan Wi-Fi di rumah Anda secara <i>real-time</i> dari mana saja melalui HP / Browser.
          </p>
        </div>

        {/* Right Controls: VIP Mode + Master Wi-Fi Panic Switch */}
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            onClick={toggleVipIsolation}
            className={`px-4 py-3.5 rounded-2xl font-bold text-xs transition flex items-center justify-center gap-2 border active:scale-95 ${
              vipActive
                ? 'bg-indigo-600 hover:bg-indigo-500 text-white border-indigo-400/50 shadow-lg shadow-indigo-600/30'
                : 'bg-slate-950/70 hover:bg-slate-800 text-indigo-300 border-indigo-500/30'
            }`}
            title="Isolasi perangkat non-keluarga sementara"
          >
            <Shield className="w-4 h-4" />
            <span>{vipActive ? 'Matikan VIP' : 'Mode VIP'}</span>
          </button>

          {boostActive && (
            <button
              onClick={() => toggleBoostMode(false)}
              className="px-4 py-3.5 rounded-2xl font-bold text-xs bg-amber-600 hover:bg-amber-500 text-white transition flex items-center gap-1.5 shadow-lg shadow-amber-600/30 active:scale-95"
            >
              <Zap className="w-4 h-4" />
              <span>Stop Boost</span>
            </button>
          )}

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
      </div>

      {/* 4 Metric Columns (2.4G & 5G are interactive toggles!) */}
      <div className="relative z-10 grid grid-cols-2 sm:grid-cols-4 gap-4 pt-6">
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

        <button
          type="button"
          onClick={() => toggleWifiBand('2g')}
          className="p-4 rounded-2xl bg-slate-950/60 hover:bg-slate-900 border border-slate-800/80 hover:border-sky-500/40 transition text-left group active:scale-98"
          title="Klik untuk nyalakan/matikan pita Wi-Fi 2.4 GHz"
        >
          <div className="flex items-center justify-between mb-1">
            <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">
              Wi-Fi 2.4 GHz
            </span>
            <Wifi className={`w-3.5 h-3.5 ${wifi24Active ? 'text-emerald-400' : 'text-slate-600'}`} />
          </div>
          <div className="flex items-center justify-between">
            <span className={`text-base font-bold ${wifi24Active ? 'text-emerald-400' : 'text-slate-500'}`}>
              {wifi24Active ? 'Aktif' : 'Mati'}
            </span>
            <span className="text-[9px] text-slate-500 group-hover:text-sky-400 transition">
              Klik toggle
            </span>
          </div>
        </button>

        <button
          type="button"
          onClick={() => toggleWifiBand('5g')}
          className="p-4 rounded-2xl bg-slate-950/60 hover:bg-slate-900 border border-slate-800/80 hover:border-indigo-500/40 transition text-left group active:scale-98"
          title="Klik untuk nyalakan/matikan pita Wi-Fi 5 GHz"
        >
          <div className="flex items-center justify-between mb-1">
            <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">
              Wi-Fi 5 GHz
            </span>
            <Wifi className={`w-3.5 h-3.5 ${wifi5Active ? 'text-emerald-400' : 'text-slate-600'}`} />
          </div>
          <div className="flex items-center justify-between">
            <span className={`text-base font-bold ${wifi5Active ? 'text-emerald-400' : 'text-slate-500'}`}>
              {wifi5Active ? 'Aktif' : 'Mati'}
            </span>
            <span className="text-[9px] text-slate-500 group-hover:text-indigo-400 transition">
              Klik toggle
            </span>
          </div>
        </button>
      </div>
    </div>
  );
}
