// frontend/src/components/devices/DeviceCard.jsx
import React, { useState } from 'react';
import { useApp } from '../../context/AppContext';
import {
  Laptop, Smartphone, Tv, HardDrive, Shield, ShieldAlert,
  Settings, Zap, Clock, AlertTriangle, Gauge, Power
} from 'lucide-react';
import { formatMac, getSignalStrength, formatDuration } from '../../utils/formatters';
import { routerApi } from '../../api/routerApi';

export function DeviceCard({ device }) {
  const { routerData, deviceSpeedHistory, toggleBlockDevice, setSelectedDevice, setActiveModal, showToast, refreshData } = useApp();
  const [isSteering, setIsSteering] = useState(false);
  const [isWaking, setIsWaking] = useState(false);

  const isBlocked = Boolean(device.is_blocked);
  const name = device.custom_name || device.name || device.hostname || 'Perangkat Tanpa Nama';
  const ip = device.ip || '-';
  const mac = formatMac(device.mac);
  const speedSamples = deviceSpeedHistory?.[String(device.mac || '').toUpperCase()] || [];
  const currentKbps = Number(device.speed_kbps || 0);
  const speedLabel = currentKbps >= 1024 ? `${(currentKbps / 1024).toFixed(1)} Mbps` : `${Math.round(currentKbps)} Kbps`;
  const band = device.band || (device.freq ? `${device.freq}GHz` : '2.4GHz');
  const signal = getSignalStrength(device.rssi);
  const isVip = Boolean(device.is_vip);
  const speedLimitMbps = Number(device.speed_limit_mbps || 0);
  const distanceM = Number(device.distance_m || 0);
  const maxDistanceM = Number(device.max_distance_m || 0);
  const isBoostTarget = routerData?.boost_mode?.active && routerData?.boost_mode?.target_mac?.toUpperCase() === String(device.mac || '').toUpperCase();
  const canSteer5g = Boolean(device.can_steer_5g || (!isBlocked && (String(band).includes('2.4') || String(band) === '2G') && (device.rssi >= -68)));
  const inDeadZone = Boolean(device.in_dead_zone || (device.rssi && device.rssi < -78));
  const guestRemainingSec = device.guest_remaining_sec;

  const handleSteer5g = async () => {
    setIsSteering(true);
    try {
      showToast(`Mengarahkan ${name} ke frekuensi 5 GHz...`, 'info');
      await routerApi.steerTo5g(device.mac);
      showToast(`${name} berhasil dialihkan ke 5 GHz!`, 'success');
      refreshData();
    } catch (err) {
      showToast(`Gagal alihkan: ${err.message}`, 'rose');
    } finally {
      setIsSteering(false);
    }
  };

  const handleWake = async () => {
    setIsWaking(true);
    try {
      showToast(`Mengirim Magic Packet Wake-on-LAN ke ${name}...`, 'info');
      await routerApi.wakeDevice(device.mac);
      showToast(`Paket Wake-on-LAN terkirim ke ${name}!`, 'success');
    } catch (err) {
      showToast(`Gagal WoL: ${err.message}`, 'rose');
    } finally {
      setIsWaking(false);
    }
  };

  const getDeviceIcon = () => {
    const lower = name.toLowerCase();
    if (lower.includes('desktop') || lower.includes('pc') || lower.includes('laptop') || lower.includes('macbook')) {
      return <Laptop className="w-4 h-4 text-sky-400" />;
    }
    if (lower.includes('infinix') || lower.includes('galaxy') || lower.includes('iphone') || lower.includes('phone') || lower.includes('redmi') || lower.includes('poco') || lower.includes('vivo') || lower.includes('oppo') || lower.includes('realme')) {
      return <Smartphone className="w-4 h-4 text-emerald-400" />;
    }
    if (lower.includes('tv') || lower.includes('android-tv') || lower.includes('chromecast')) {
      return <Tv className="w-4 h-4 text-amber-400" />;
    }
    return <HardDrive className="w-4 h-4 text-indigo-400" />;
  };

  return (
    <div className={`p-4 rounded-3xl border transition-all duration-200 flex flex-col justify-between ${
      isBlocked
        ? 'bg-rose-950/20 border-rose-500/30 shadow-lg shadow-rose-950/20'
        : isBoostTarget
        ? 'bg-amber-950/15 border-amber-500/40 shadow-lg shadow-amber-950/20'
        : 'bg-slate-900/70 border-slate-800/80 hover:border-slate-700/80 shadow-md'
    }`}>
      <div>
        {/* Header: Device Icon, Name, and Quick Status */}
        <div className="flex items-start justify-between gap-3 mb-2.5">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className={`p-2 rounded-2xl border shrink-0 ${
              isBlocked ? 'bg-rose-500/10 border-rose-500/30' : 'bg-slate-800 border-slate-700/60'
            }`}>
              {getDeviceIcon()}
            </div>
            <div className="overflow-hidden">
              <h4 className="text-xs sm:text-sm font-bold text-white truncate" title={name}>
                {name}
              </h4>
              <span className="text-[10px] font-mono text-slate-400 block truncate">
                {ip}{device.vendor ? ` • ${device.vendor}` : ''}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-1 shrink-0 flex-wrap justify-end">
            {isBoostTarget && (
              <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40 flex items-center gap-1">
                <Zap className="w-2.5 h-2.5" /> BOOST
              </span>
            )}
            {speedLimitMbps > 0 && (
              <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-sky-500/15 text-sky-300 border border-sky-500/30 flex items-center gap-1">
                <Gauge className="w-2.5 h-2.5" /> {speedLimitMbps}M
              </span>
            )}
            {maxDistanceM > 0 && (
              <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
                Maks {maxDistanceM}m
              </span>
            )}
            {guestRemainingSec && (
              <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-amber-500/15 text-amber-300 border border-amber-500/30 flex items-center gap-1">
                <Clock className="w-2.5 h-2.5" /> {formatDuration(Math.ceil(guestRemainingSec / 60))}
              </span>
            )}
            {inDeadZone && (
              <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-rose-500/15 text-rose-300 border border-rose-500/30 flex items-center gap-1" title="Sinyal sangat lemah">
                <AlertTriangle className="w-2.5 h-2.5" /> Zona Mati
              </span>
            )}
            {isVip && (
              <span className="px-2 py-0.5 rounded-full text-[9px] font-bold bg-amber-500/15 text-amber-300 border border-amber-500/30 flex items-center gap-1">
                <Zap className="w-2.5 h-2.5" /> VIP
              </span>
            )}
            <span className={`px-2 py-0.5 rounded-full text-[9px] font-bold uppercase tracking-wider border ${
              isBlocked
                ? 'bg-rose-500/15 text-rose-300 border-rose-500/30'
                : 'bg-emerald-500/10 text-emerald-400 border-emerald-500/25'
            }`}>
              {isBlocked ? 'Diblokir' : 'Terhubung'}
            </span>
          </div>
        </div>

        {/* Info Grid: MAC, Band, Signal */}
        <div className="grid grid-cols-3 gap-2 py-2.5 border-y border-slate-800/60 font-mono text-[10px] text-slate-400">
          <div>
            <span className="text-[8px] text-slate-500 block uppercase">MAC Address</span>
            <span className="font-bold text-slate-300 truncate block" title={mac}>{mac}</span>
          </div>
          <div>
            <span className="text-[8px] text-slate-500 block uppercase">Wi-Fi Band</span>
            <span className="font-bold text-slate-300">{band}</span>
          </div>
          <div>
            <span className="text-[8px] text-slate-500 block uppercase">Sinyal / Jarak</span>
            <span className={`font-bold ${signal.color}`}>
              {signal.label}{distanceM > 0 && !isBlocked ? ` (~${distanceM}m)` : ''}
            </span>
          </div>
        </div>

        {/* Live Bandwidth Sparkline */}
        {!isBlocked && speedSamples.length >= 2 && (
          <div className="flex items-center justify-between gap-2 pt-2">
            <span className="text-[9px] font-mono text-slate-500">
              LIVE: <b className="text-sky-400">{speedLabel}</b>
            </span>
            <svg viewBox="0 0 80 18" className="w-20 h-4 overflow-visible">
              <polyline
                fill="none"
                stroke="#38bdf8"
                strokeWidth="1.6"
                strokeLinecap="round"
                strokeLinejoin="round"
                points={(() => {
                  const maxV = Math.max(100, ...speedSamples);
                  const step = 80 / Math.max(1, speedSamples.length - 1);
                  return speedSamples.map((v, i) => `${(i * step).toFixed(1)},${(16 - (v / maxV) * 14).toFixed(1)}`).join(' ');
                })()}
              />
            </svg>
          </div>
        )}
      </div>

      {/* Action Buttons */}
      <div className="flex items-center justify-between gap-2 pt-3 mt-1">
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => {
              setSelectedDevice(device);
              setActiveModal('deviceDetail');
            }}
            className="px-2.5 py-1.5 rounded-xl bg-slate-800/80 hover:bg-slate-800 border border-slate-700/60 text-slate-300 hover:text-white text-xs font-semibold transition flex items-center gap-1.5"
          >
            <Settings className="w-3.5 h-3.5 text-slate-400" />
            <span>Kelola</span>
          </button>

          {canSteer5g && (
            <button
              onClick={handleSteer5g}
              disabled={isSteering}
              className="px-2 py-1.5 rounded-xl bg-indigo-500/15 hover:bg-indigo-500/25 border border-indigo-500/30 text-indigo-300 text-xs font-bold transition flex items-center gap-1"
              title="Alihkan paksa ke Wi-Fi 5 GHz yang lebih kencang"
            >
              <Zap className={`w-3 h-3 text-indigo-400 ${isSteering ? 'animate-bounce' : ''}`} />
              <span className="hidden sm:inline">5GHz</span>
            </button>
          )}

          {!isBlocked && (
            <button
              onClick={handleWake}
              disabled={isWaking}
              className="p-1.5 rounded-xl bg-cyan-500/10 hover:bg-cyan-500/20 border border-cyan-500/25 text-cyan-400 transition"
              title="Kirim Wake-on-LAN (Nyalakan PC/Laptop)"
            >
              <Power className={`w-3.5 h-3.5 ${isWaking ? 'animate-pulse' : ''}`} />
            </button>
          )}
        </div>

        <button
          onClick={() => toggleBlockDevice(device.mac, isBlocked)}
          disabled={device.is_self}
          className={`px-3 py-1.5 rounded-xl text-xs font-bold transition flex items-center gap-1.5 shadow-sm active:scale-95 ${
            device.is_self
              ? 'bg-slate-800 text-slate-500 cursor-not-allowed'
              : isBlocked
              ? 'bg-emerald-600 hover:bg-emerald-500 text-white shadow-emerald-600/30'
              : 'bg-rose-600/80 hover:bg-rose-600 text-white shadow-rose-600/30'
          }`}
          title={device.is_self ? 'Home Agent dilindungi (anti-lockout)' : ''}
        >
          {isBlocked ? <Shield className="w-3.5 h-3.5" /> : <ShieldAlert className="w-3.5 h-3.5" />}
          <span>{device.is_self ? 'Agent' : isBlocked ? 'Buka' : 'Blokir'}</span>
        </button>
      </div>
    </div>
  );
}
