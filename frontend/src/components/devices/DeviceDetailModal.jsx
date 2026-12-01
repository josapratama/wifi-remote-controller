// frontend/src/components/devices/DeviceDetailModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import {
  Settings, Shield, ShieldAlert, Zap, Gauge, Edit3, Tag,
  Power, Clock, Lock, Flame, XCircle, Ruler
} from 'lucide-react';
import { routerApi } from '../../api/routerApi';
import { formatMac, formatDuration } from '../../utils/formatters';

const BLOCKABLE_APPS = [
  { id: 'tiktok', label: 'TikTok' },
  { id: 'youtube', label: 'YouTube' },
  { id: 'instagram', label: 'Instagram' },
  { id: 'facebook', label: 'Facebook' },
  { id: 'netflix', label: 'Netflix' },
  { id: 'roblox', label: 'Roblox' },
  { id: 'mlbb', label: 'Mobile Legends' },
  { id: 'freefire', label: 'Free Fire' }
];

export function DeviceDetailModal() {
  const {
    activeModal, setActiveModal, selectedDevice, showToast,
    refreshData, toggleBlockDevice, toggleBoostMode
  } = useApp();

  const [tab, setTab] = useState('profile'); // 'profile' | 'parental' | 'tools'
  const [customName, setCustomName] = useState('');
  const [group, setGroup] = useState('umum');
  const [isVip, setIsVip] = useState(false);
  const [speedLimitMbps, setSpeedLimitMbps] = useState(0);
  const [maxDistanceM, setMaxDistanceM] = useState(0);

  // Parental limits state
  const [blockedApps, setBlockedApps] = useState([]);
  const [maxDailyQuotaMb, setMaxDailyQuotaMb] = useState(0);
  const [maxScreenTimeMins, setMaxScreenTimeMins] = useState(0);
  const [quotaUsedMb, setQuotaUsedMb] = useState(0);
  const [screenTimeMins, setScreenTimeMins] = useState(0);

  // Guest timer state
  const [guestDuration, setGuestDuration] = useState(60);
  const [rssiHistory, setRssiHistory] = useState([]);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (selectedDevice && activeModal === 'deviceDetail') {
      setTab('profile');
      setCustomName(selectedDevice.custom_name || selectedDevice.name || selectedDevice.hostname || '');
      setGroup(selectedDevice.group || 'umum');
      setIsVip(Boolean(selectedDevice.is_vip));
      setSpeedLimitMbps(Number(selectedDevice.speed_limit_mbps || 0));
      setMaxDistanceM(Number(selectedDevice.max_distance_m || 0));

      routerApi.getDeviceLimits(selectedDevice.mac).then((d) => {
        if (d) {
          setBlockedApps(Array.isArray(d.blocked_apps) ? d.blocked_apps : []);
          setMaxDailyQuotaMb(Number(d.max_daily_quota_mb || 0));
          setMaxScreenTimeMins(Number(d.max_screen_time_mins || 0));
          setQuotaUsedMb(Number(d.quota_used_mb || 0));
          setScreenTimeMins(Number(d.screen_time_mins || 0));
          if (d.speed_limit_mbps !== undefined && Number(d.speed_limit_mbps) > 0) {
            setSpeedLimitMbps(Number(d.speed_limit_mbps));
          }
        }
      }).catch(() => {});
      routerApi.getDeviceRssiHistory(selectedDevice.mac).then((h) => {
        setRssiHistory(Array.isArray(h?.history) ? h.history : []);
      }).catch(() => setRssiHistory([]));
    }
  }, [selectedDevice, activeModal]);

  if (!selectedDevice) return null;

  const isBlocked = Boolean(selectedDevice.is_blocked);
  const mac = formatMac(selectedDevice.mac);
  const displayName = selectedDevice.custom_name || selectedDevice.name || selectedDevice.hostname || 'Device';

  const handleSaveProfile = async () => {
    setIsSaving(true);
    try {
      showToast('Menyimpan pengaturan perangkat & QoS...', 'info');
      await routerApi.updateDeviceMeta(selectedDevice.mac, {
        name: customName.trim(),
        group,
        is_vip: isVip,
        max_distance_m: Number(maxDistanceM) || 0
      });
      await routerApi.setSpeedLimit(selectedDevice.mac, speedLimitMbps).catch((err) => {
        console.warn('Speed limit warning:', err.message);
      });
      showToast('Pengaturan perangkat berhasil disimpan!', 'success');
      setActiveModal(null);
      refreshData();
    } catch (e) {
      showToast(`Gagal: ${e.message}`, 'rose');
    } finally {
      setIsSaving(false);
    }
  };

  const handleSaveParental = async () => {
    setIsSaving(true);
    try {
      showToast('Menyimpan batas aplikasi & waktu layar...', 'info');
      await routerApi.setDeviceLimits(selectedDevice.mac, {
        blocked_apps: blockedApps,
        max_daily_quota_mb: Number(maxDailyQuotaMb) || 0,
        max_screen_time_mins: Number(maxScreenTimeMins) || 0,
        smart_alerts: true
      });
      showToast('Aturan Parental Control berhasil diterapkan!', 'success');
      refreshData();
    } catch (e) {
      showToast(`Gagal: ${e.message}`, 'rose');
    } finally {
      setIsSaving(false);
    }
  };

  const toggleAppBlock = (appId) => {
    setBlockedApps((prev) =>
      prev.includes(appId) ? prev.filter((a) => a !== appId) : [...prev, appId]
    );
  };

  const handleStartTimer = async () => {
    setIsSaving(true);
    try {
      await routerApi.startGuestTimer(selectedDevice.mac, guestDuration);
      showToast(`Timer akses tamu ${guestDuration} menit dimulai!`, 'success');
      refreshData();
    } catch (e) {
      showToast(`Gagal: ${e.message}`, 'rose');
    } finally {
      setIsSaving(false);
    }
  };

  const handleCancelTimer = async () => {
    setIsSaving(true);
    try {
      await routerApi.cancelGuestTimer(selectedDevice.mac);
      showToast('Timer tamu dibatalkan.', 'info');
      refreshData();
    } catch (e) {
      showToast(`Gagal: ${e.message}`, 'rose');
    } finally {
      setIsSaving(false);
    }
  };

  const handleWake = async () => {
    try {
      showToast(`Mengirim Wake-on-LAN ke ${displayName}...`, 'info');
      await routerApi.wakeDevice(selectedDevice.mac);
      showToast('Paket Magic Wake-on-LAN berhasil dikirim!', 'success');
    } catch (e) {
      showToast(`Gagal WoL: ${e.message}`, 'rose');
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'deviceDetail'}
      onClose={() => setActiveModal(null)}
      title="Kelola Detail Perangkat"
      subtitle={`${displayName} (${mac})`}
      icon={<Settings className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-lg"
    >
      {/* Device Info Header */}
      <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800 grid grid-cols-3 gap-2 text-xs font-mono">
        <div>
          <span className="text-[9px] text-slate-500 uppercase block">IP Address</span>
          <span className="font-bold text-white">{selectedDevice.ip || '-'}</span>
        </div>
        <div>
          <span className="text-[9px] text-slate-500 uppercase block">MAC Address</span>
          <span className="font-bold text-white truncate block" title={mac}>{mac}</span>
        </div>
        <div>
          <span className="text-[9px] text-slate-500 uppercase block">Band / Sinyal</span>
          <span className="font-bold text-sky-400">
            {selectedDevice.band || '2.4G'} ({selectedDevice.rssi ?? '-'} dBm)
          </span>
        </div>
      </div>

      {/* Tabs */}
      <div className="grid grid-cols-3 gap-1 p-1 rounded-2xl bg-slate-950/80 border border-slate-800 text-xs font-semibold">
        {[
          { id: 'profile', label: 'Profil & QoS' },
          { id: 'parental', label: 'Parental & App' },
          { id: 'tools', label: 'Boost, WoL & Timer' }
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`py-2 rounded-xl transition ${
              tab === t.id ? 'bg-sky-600 text-white shadow-md shadow-sky-600/20' : 'text-slate-400 hover:text-white'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* TAB 1: Profile & QoS */}
      {tab === 'profile' && (
        <div className="space-y-4">
          <div className="space-y-1">
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
              <Edit3 className="w-3.5 h-3.5 text-sky-400" />
              <span>Nama Alias Perangkat</span>
            </label>
            <input
              type="text"
              value={customName}
              onChange={(e) => setCustomName(e.target.value)}
              placeholder="Contoh: Laptop Kerja Josa"
              className="w-full bg-slate-950/80 border border-slate-800 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-sky-500"
            />
          </div>

          <div className="space-y-1">
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
              <Tag className="w-3.5 h-3.5 text-indigo-400" />
              <span>Kategori / Grup</span>
            </label>
            <div className="grid grid-cols-4 gap-2">
              {['keluarga', 'iot', 'tamu', 'umum'].map((grp) => (
                <button
                  key={grp}
                  type="button"
                  onClick={() => setGroup(grp)}
                  className={`py-2 rounded-xl text-xs font-semibold uppercase tracking-wider transition ${
                    group === grp
                      ? 'bg-sky-600 text-white shadow-md shadow-sky-600/30'
                      : 'bg-slate-950/60 text-slate-400 hover:text-white border border-slate-800'
                  }`}
                >
                  {grp}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-1">
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
              <Gauge className="w-3.5 h-3.5 text-amber-400" />
              <span>Batas Kecepatan QoS (Mbps)</span>
            </label>
            <div className="grid grid-cols-5 gap-1.5">
              {[
                { val: 0, label: 'Bebas' },
                { val: 1, label: '1M' },
                { val: 2, label: '2M' },
                { val: 5, label: '5M' },
                { val: 10, label: '10M' }
              ].map((spd) => (
                <button
                  key={spd.val}
                  type="button"
                  onClick={() => setSpeedLimitMbps(spd.val)}
                  className={`py-2 rounded-xl text-xs font-semibold transition ${
                    speedLimitMbps === spd.val
                      ? 'bg-amber-600 text-white shadow-md shadow-amber-600/30'
                      : 'bg-slate-950/60 text-slate-400 hover:text-white border border-slate-800'
                  }`}
                >
                  {spd.label}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
                <Ruler className="w-3.5 h-3.5 text-indigo-400" />
                <span>Batas Jarak Maksimal (Estimasi Sinyal RSSI)</span>
              </label>
              {selectedDevice.distance_m > 0 && (
                <span className="text-[10px] font-mono text-sky-400">
                  Saat ini: ~{selectedDevice.distance_m}m ({selectedDevice.rssi} dBm)
                </span>
              )}
            </div>
            <div className="grid grid-cols-5 gap-1.5">
              {[
                { val: 0, label: 'Bebas' },
                { val: 5, label: '5 m' },
                { val: 7, label: '7 m' },
                { val: 10, label: '10 m' },
                { val: 15, label: '15 m' }
              ].map((dOpt) => (
                <button
                  key={dOpt.val}
                  type="button"
                  onClick={() => setMaxDistanceM(dOpt.val)}
                  className={`py-2 rounded-xl text-xs font-semibold transition ${
                    Number(maxDistanceM) === dOpt.val
                      ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/30'
                      : 'bg-slate-950/60 text-slate-400 hover:text-white border border-slate-800'
                  }`}
                >
                  {dOpt.label}
                </button>
              ))}
            </div>
            {maxDistanceM > 0 && (
              <p className="text-[10px] text-slate-400 leading-snug">
                Estimasi jarak dihitung dari RSSI modem (dipengaruhi tembok/halangan). Jika melewati ~{maxDistanceM}m selama ±20 detik, perangkat diputus otomatis dan perlu dibuka manual saat kembali mendekat.
              </p>
            )}
            {rssiHistory.length > 1 && (
              <div className="pt-2 border-t border-slate-800/80 space-y-1.5">
                <div className="flex items-center justify-between text-[10px] text-slate-400">
                  <span>Riwayat Sinyal &amp; Jarak ({rssiHistory.length} sampel)</span>
                  <span className="font-mono text-slate-300">
                    {rssiHistory[rssiHistory.length - 1]?.rssi} dBm
                    {rssiHistory[rssiHistory.length - 1]?.distance_m ? ` (~${rssiHistory[rssiHistory.length - 1].distance_m}m)` : ''}
                  </span>
                </div>
                <div className="flex items-end gap-1 h-10 bg-slate-950/70 rounded-xl p-1.5 border border-slate-800/80">
                  {rssiHistory.slice(-24).map((pt, idx) => {
                    const pct = Math.max(12, Math.min(100, Math.round(((Number(pt.rssi || -90) + 100) / 65) * 100)));
                    const barColor = pt.rssi >= -65 ? 'bg-emerald-400' : pt.rssi >= -78 ? 'bg-amber-400' : 'bg-rose-400';
                    return (
                      <div
                        key={idx}
                        title={`${pt.time}: ${pt.rssi} dBm${pt.distance_m ? ` (~${pt.distance_m}m)` : ''}`}
                        style={{ height: `${pct}%` }}
                        className={`flex-1 rounded-sm ${barColor} opacity-85 hover:opacity-100 transition-all`}
                      />
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          <div className="p-3.5 rounded-2xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Zap className="w-4 h-4 text-amber-400" />
              <div>
                <span className="text-xs font-bold text-white block">Prioritas VIP Bandwidth</span>
                <span className="text-[10px] text-slate-400">Tandai perangkat prioritas utama keluarga</span>
              </div>
            </div>
            <input
              type="checkbox"
              checked={isVip}
              onChange={(e) => setIsVip(e.target.checked)}
              className="w-4 h-4 accent-amber-500 rounded cursor-pointer"
            />
          </div>

          <div className="flex items-center justify-between gap-3 pt-3 border-t border-slate-800/80">
            <button
              type="button"
              disabled={selectedDevice.is_self}
              onClick={() => {
                toggleBlockDevice(selectedDevice.mac, isBlocked);
                setActiveModal(null);
              }}
              className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-1.5 ${
                selectedDevice.is_self
                  ? 'bg-slate-800 text-slate-500 cursor-not-allowed'
                  : isBlocked
                  ? 'bg-emerald-600 hover:bg-emerald-500 text-white'
                  : 'bg-rose-600/80 hover:bg-rose-600 text-white'
              }`}
            >
              {isBlocked ? <Shield className="w-3.5 h-3.5" /> : <ShieldAlert className="w-3.5 h-3.5" />}
              <span>{isBlocked ? 'Buka Blokir' : 'Blokir Perangkat'}</span>
            </button>

            <button
              type="button"
              onClick={handleSaveProfile}
              disabled={isSaving}
              className="px-5 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-bold transition shadow-md shadow-sky-600/20"
            >
              {isSaving ? 'Menyimpan...' : 'Simpan Perubahan'}
            </button>
          </div>
        </div>
      )}

      {/* TAB 2: Parental Control & App Blocker */}
      {tab === 'parental' && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-2 text-xs font-mono">
            <div className="p-3 rounded-2xl bg-slate-950/70 border border-slate-800">
              <span className="text-[9px] text-slate-500 uppercase block">Kuota Terpakai Hari Ini</span>
              <span className="font-bold text-sky-400">{quotaUsedMb.toFixed(1)} MB</span>
            </div>
            <div className="p-3 rounded-2xl bg-slate-950/70 border border-slate-800">
              <span className="text-[9px] text-slate-500 uppercase block">Waktu Layar Hari Ini</span>
              <span className="font-bold text-indigo-400">{screenTimeMins} Menit</span>
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
              <Lock className="w-3.5 h-3.5 text-rose-400" />
              <span>Blokir Aplikasi Spesifik (DNS Sinkhole)</span>
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {BLOCKABLE_APPS.map((app) => {
                const blocked = blockedApps.includes(app.id);
                return (
                  <button
                    key={app.id}
                    type="button"
                    onClick={() => toggleAppBlock(app.id)}
                    className={`py-2 px-2 rounded-xl text-[11px] font-bold border transition ${
                      blocked
                        ? 'bg-rose-600/20 text-rose-300 border-rose-500/50'
                        : 'bg-slate-950/60 text-slate-400 border-slate-800 hover:text-white'
                    }`}
                  >
                    {blocked ? '🚫 ' : ''}{app.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-[10px] font-bold text-slate-400 uppercase block mb-1">
                Batas Kuota Harian (MB, 0=Bebas)
              </label>
              <input
                type="number"
                min="0"
                value={maxDailyQuotaMb}
                onChange={(e) => setMaxDailyQuotaMb(Number(e.target.value))}
                className="w-full bg-slate-950/80 border border-slate-800 rounded-xl px-3 py-2 text-xs text-white font-mono"
              />
            </div>
            <div>
              <label className="text-[10px] font-bold text-slate-400 uppercase block mb-1">
                Batas Layar (Menit, 0=Bebas)
              </label>
              <input
                type="number"
                min="0"
                max="1440"
                value={maxScreenTimeMins}
                onChange={(e) => setMaxScreenTimeMins(Number(e.target.value))}
                className="w-full bg-slate-950/80 border border-slate-800 rounded-xl px-3 py-2 text-xs text-white font-mono"
              />
            </div>
          </div>

          <button
            type="button"
            onClick={handleSaveParental}
            disabled={isSaving}
            className="w-full py-2.5 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold transition shadow-md shadow-rose-600/20"
          >
            {isSaving ? 'Menyimpan...' : 'Simpan Aturan Parental Control'}
          </button>
        </div>
      )}

      {/* TAB 3: Gaming Boost, Wake-on-LAN & Guest Timer */}
      {tab === 'tools' && (
        <div className="space-y-3">
          {/* Gaming / Work Boost */}
          <div className="p-4 rounded-2xl bg-amber-950/20 border border-amber-500/25 flex items-center justify-between gap-3">
            <div>
              <span className="text-xs font-bold text-amber-300 flex items-center gap-1.5">
                <Flame className="w-4 h-4" /> Gaming / Work Boost (60 Menit)
              </span>
              <p className="text-[10px] text-slate-400 mt-0.5">
                Prioritaskan ping rendah khusus perangkat ini; perangkat lain sementara dibatasi 5 Mbps.
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                toggleBoostMode(true, selectedDevice.mac, 60);
                setActiveModal(null);
              }}
              className="px-3.5 py-2 rounded-xl bg-amber-600 hover:bg-amber-500 text-white text-xs font-bold shrink-0"
            >
              Boost 1 Jam
            </button>
          </div>

          {/* Wake-on-LAN */}
          <div className="p-4 rounded-2xl bg-cyan-950/20 border border-cyan-500/25 flex items-center justify-between gap-3">
            <div>
              <span className="text-xs font-bold text-cyan-300 flex items-center gap-1.5">
                <Power className="w-4 h-4" /> Remote Wake-on-LAN (WoL)
              </span>
              <p className="text-[10px] text-slate-400 mt-0.5">
                Kirim Magic Packet dari Raspberry Pi untuk menyalakan PC / laptop dari jarak jauh.
              </p>
            </div>
            <button
              type="button"
              onClick={handleWake}
              className="px-3.5 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-bold shrink-0"
            >
              Nyalakan PC
            </button>
          </div>

          {/* Guest Temporary Timer */}
          <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-white flex items-center gap-1.5">
                <Clock className="w-4 h-4 text-emerald-400" /> Timer Akses Tamu Sementara
              </span>
              {selectedDevice.guest_remaining_sec && (
                <span className="text-[10px] font-bold text-amber-400">
                  Sisa {formatDuration(Math.ceil(selectedDevice.guest_remaining_sec / 60))}
                </span>
              )}
            </div>

            <div className="flex items-center gap-2">
              <select
                value={guestDuration}
                onChange={(e) => setGuestDuration(Number(e.target.value))}
                className="flex-1 bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              >
                <option value={30}>30 Menit</option>
                <option value={60}>1 Jam</option>
                <option value={120}>2 Jam</option>
                <option value={240}>4 Jam</option>
                <option value={720}>12 Jam</option>
              </select>
              <button
                type="button"
                onClick={handleStartTimer}
                disabled={isSaving}
                className="px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold"
              >
                Mulai Timer
              </button>
              {selectedDevice.guest_remaining_sec && (
                <button
                  type="button"
                  onClick={handleCancelTimer}
                  disabled={isSaving}
                  className="p-2 rounded-xl bg-rose-500/20 text-rose-400 hover:bg-rose-500/30"
                  title="Batalkan Timer"
                >
                  <XCircle className="w-4 h-4" />
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </Modal>
  );
}
