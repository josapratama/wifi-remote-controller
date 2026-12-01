// frontend/src/components/dashboard/NetworkStatsGrid.jsx
import React from 'react';
import { useApp } from '../../context/AppContext';
import { Activity, Gauge, Network, Satellite, Cable } from 'lucide-react';
import { formatSpeed } from '../../utils/formatters';

export function NetworkStatsGrid() {
  const { routerData, setActiveModal } = useApp();
  const gpon = routerData?.optical_info || {};
  const rxPower = gpon.rx_power || '-- dBm';
  const txPower = gpon.tx_power || '-- dBm';
  const healthLabel = gpon.health_status ? gpon.health_status.split(' ')[0] : 'Menunggu';
  const pingVal = routerData?.network_health?.ping_ms ?? routerData?.speedtest?.ping_ms;
  const ping = pingVal !== undefined && pingVal !== null && Number(pingVal) > 0 ? `${pingVal} ms` : '-- ms';
  const hasNetHealth = routerData?.network_health && routerData.network_health.internet_online !== undefined;
  const isOnline = hasNetHealth ? Boolean(routerData.network_health.internet_online) : false;
  const autoHealActive = Boolean(routerData?.network_health?.auto_heal);
  const speed = routerData?.speedtest || { download_mbps: 0, upload_mbps: 0 };
  const starlink = routerData?.starlink || {};
  const isStarlinkOnline = Boolean(starlink.online || starlink.connected);
  const obstruction = starlink.obstruction_percent !== undefined && starlink.obstruction_percent !== null
    ? `${starlink.obstruction_percent}%`
    : '--';

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
      {/* 1. Sinyal Fiber GPON */}
      <div className="p-4 sm:p-5 rounded-3xl bg-slate-900/80 border border-slate-800/80 flex flex-col justify-between">
        <div className="flex items-start justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-xl bg-amber-500/10 text-amber-400">
              <Activity className="w-4 h-4" />
            </div>
            <div>
              <h4 className="text-xs font-bold text-white">Sinyal Fiber</h4>
              <span className="text-[10px] text-slate-400 font-medium">GPON IndiHome</span>
            </div>
          </div>
          <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/25">
            {healthLabel}
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-800/60 font-mono text-[11px]">
          <div>
            <span className="text-[9px] text-slate-500 block">RX POWER</span>
            <span className="font-bold text-slate-200">{rxPower}</span>
          </div>
          <div>
            <span className="text-[9px] text-slate-500 block">TX POWER</span>
            <span className="font-bold text-slate-200">{txPower}</span>
          </div>
        </div>
      </div>

      {/* 2. Latensi & ISP */}
      <div className="p-4 sm:p-5 rounded-3xl bg-slate-900/80 border border-slate-800/80 flex flex-col justify-between">
        <div className="flex items-start justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-xl bg-sky-500/10 text-sky-400">
              <Network className="w-4 h-4" />
            </div>
            <div>
              <h4 className="text-xs font-bold text-white">Latensi & ISP</h4>
              <span className="text-[10px] text-slate-400 font-medium">Ping Cloudflare/Google</span>
            </div>
          </div>
          <span className={`px-2 py-0.5 rounded-full text-[9px] font-bold border ${
            !hasNetHealth
              ? 'bg-slate-800 text-slate-400 border-slate-700'
              : isOnline
              ? 'bg-sky-500/10 text-sky-400 border-sky-500/25'
              : 'bg-rose-500/10 text-rose-400 border-rose-500/25'
          }`}>
            {!hasNetHealth ? 'Menunggu' : isOnline ? 'Online' : 'RTO'}
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-800/60 font-mono text-[11px]">
          <div>
            <span className="text-[9px] text-slate-500 block">PING DNS</span>
            <span className="font-bold text-slate-200">{ping}</span>
          </div>
          <div>
            <span className="text-[9px] text-slate-500 block">AUTO-HEAL</span>
            <span className={`font-bold ${autoHealActive ? 'text-emerald-400' : 'text-slate-500'}`}>
              {hasNetHealth ? (autoHealActive ? 'Aktif' : 'Nonaktif') : '--'}
            </span>
          </div>
        </div>
      </div>

      {/* 3. Kecepatan Riil Speedtest */}
      <div className="p-4 sm:p-5 rounded-3xl bg-slate-900/80 border border-slate-800/80 flex flex-col justify-between">
        <div className="flex items-start justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-xl bg-indigo-500/10 text-indigo-400">
              <Gauge className="w-4 h-4" />
            </div>
            <div>
              <h4 className="text-xs font-bold text-white">Kecepatan Riil</h4>
              <span className="text-[10px] text-slate-400 font-medium">Uji Speedtest Ookla</span>
            </div>
          </div>
          <button
            onClick={() => setActiveModal('speedtest')}
            className="text-[10px] text-sky-400 hover:text-sky-300 font-semibold underline"
          >
            Uji Ulang
          </button>
        </div>
        <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-800/60 font-mono text-[11px]">
          <div>
            <span className="text-[9px] text-slate-500 block">DOWNLOAD</span>
            <span className="font-bold text-sky-400">{formatSpeed(speed.download_mbps)}</span>
          </div>
          <div>
            <span className="text-[9px] text-slate-500 block">UPLOAD</span>
            <span className="font-bold text-indigo-400">{formatSpeed(speed.upload_mbps)}</span>
          </div>
        </div>
      </div>

      {/* 4. Port LAN Fisik */}
      <div className="p-4 sm:p-5 rounded-3xl bg-slate-900/80 border border-slate-800/80 flex flex-col justify-between">
        <div className="flex items-start justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-xl bg-emerald-500/10 text-emerald-400">
              <Cable className="w-4 h-4" />
            </div>
            <div>
              <h4 className="text-xs font-bold text-white">Port LAN Fisik</h4>
              <span className="text-[10px] text-slate-400 font-medium">HG8145V5 Switch</span>
            </div>
          </div>
          <span className="text-[9px] font-mono text-slate-400">1 Gbps</span>
        </div>
        <div className="grid grid-cols-4 gap-1.5 pt-2 border-t border-slate-800/60 text-center font-mono text-[10px]">
          {[1, 2, 3, 4].map((pNum) => {
            const rawPort = (routerData?.lan_ports || []).find((p) => p.port === pNum || p.name === `LAN${pNum}` || p.id === pNum);
            const isUp = rawPort ? (String(rawPort.status).toLowerCase() === 'up' || String(rawPort.status).toLowerCase() === 'connected' || rawPort.connected) : false;
            const speed = rawPort?.speed || (isUp ? '1G' : 'Down');

            return (
              <div
                key={pNum}
                className={`p-1 rounded border transition-colors ${
                  isUp ? 'bg-emerald-500/10 border-emerald-500/30' : 'bg-slate-950/60 border-slate-800'
                }`}
              >
                <span className="text-[9px] text-slate-500 block">LAN {pNum}</span>
                <span className={`font-bold ${isUp ? 'text-emerald-400' : 'text-slate-500'}`}>
                  {isUp ? (speed.includes('M') ? speed : '1 Gbps') : 'Down'}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {/* 5. Satelit Starlink LEO Card */}
      <div
        onClick={() => setActiveModal('starlink')}
        className="p-4 sm:p-5 rounded-3xl bg-gradient-to-br from-indigo-950/40 via-slate-900/80 to-slate-900/80 border border-indigo-500/20 hover:border-indigo-500/40 cursor-pointer transition flex flex-col justify-between group"
      >
        <div className="flex items-start justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <div className="p-2 rounded-xl bg-indigo-500/15 text-indigo-400 group-hover:scale-110 transition-transform">
              <Satellite className="w-4 h-4" />
            </div>
            <div>
              <h4 className="text-xs font-bold text-white group-hover:text-indigo-300 transition-colors">
                Starlink Satelit
              </h4>
              <span className="text-[10px] text-slate-400 font-medium">Orbit LEO SpaceX</span>
            </div>
          </div>
          <span className={`px-2 py-0.5 rounded-full text-[9px] font-bold border ${
            isStarlinkOnline
              ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
              : 'bg-indigo-500/10 text-indigo-400 border-indigo-500/30'
          }`}>
            {isStarlinkOnline ? 'Tersambung' : 'Standby / Siap'}
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-800/60 font-mono text-[11px]">
          <div>
            <span className="text-[9px] text-slate-500 block">RINTANGAN</span>
            <span className="font-bold text-slate-300">0.0% (Clear)</span>
          </div>
          <div>
            <span className="text-[9px] text-slate-500 block">STATUS DISH</span>
            <span className="font-bold text-indigo-300">Detail &rarr;</span>
          </div>
        </div>
      </div>
    </div>
  );
}
