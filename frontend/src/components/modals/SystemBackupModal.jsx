// frontend/src/components/modals/SystemBackupModal.jsx
import React, { useState, useEffect, useRef } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import {
  HardDriveDownload, Upload, ShieldCheck, LogOut, Monitor,
  Cpu, RefreshCw, AlertTriangle, Lock, Save, Activity
} from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';
import { authApi } from '../../api/client';

export function SystemBackupModal() {
  const { activeModal, setActiveModal, showToast, refreshData, confirmAction } = useApp();
  const [sessions, setSessions] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [allowlistEnabled, setAllowlistEnabled] = useState(false);
  const [allowedIpsText, setAllowedIpsText] = useState('');
  const [loadError, setLoadError] = useState('');
  const [isLoadingData, setIsLoadingData] = useState(false);
  const [isBusy, setIsBusy] = useState(false);
  const [healthReport, setHealthReport] = useState(null);
  const [isCheckingHealth, setIsCheckingHealth] = useState(false);
  const fileInputRef = useRef(null);

  const handleRunHealthCheck = async () => {
    setIsCheckingHealth(true);
    try {
      const res = await advancedApi.runSystemHealthCheck();
      setHealthReport(res);
      if (res?.ok) {
        showToast('Diagnostik end-to-end selesai!', 'success');
      } else {
        showToast(res?.message || 'Sebagian komponen tidak aktif.', 'amber');
      }
    } catch (err) {
      showToast(`Gagal diagnostik: ${err.message}`, 'rose');
    } finally {
      setIsCheckingHealth(false);
    }
  };

  const loadAll = async () => {
    setIsLoadingData(true);
    setLoadError('');
    try {
      const [sessRes, metRes, ipRes] = await Promise.all([
        authApi.getSessions(),
        advancedApi.getSystemMetrics().catch(() => null),
        advancedApi.getIpAllowlist().catch(() => null)
      ]);
      if (Array.isArray(sessRes?.sessions)) setSessions(sessRes.sessions);
      if (metRes) setMetrics(metRes);
      if (ipRes) {
        setAllowlistEnabled(Boolean(ipRes.enabled));
        setAllowedIpsText(Array.isArray(ipRes.allowed_ips) ? ipRes.allowed_ips.join(', ') : '');
      }
    } catch (e) {
      setLoadError(e.message || 'Gagal memuat data sistem & sesi.');
    } finally {
      setIsLoadingData(false);
    }
  };

  useEffect(() => {
    if (activeModal === 'systemBackup') {
      loadAll();
    }
  }, [activeModal]);

  const handleDownloadBackup = async () => {
    setIsBusy(true);
    try {
      showToast('Menyiapkan file backup konfigurasi cloud...', 'info');
      const data = await advancedApi.getBackupFull();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `wifi-controller-backup-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      showToast('File backup konfigurasi berhasil diunduh!', 'success');
    } catch (err) {
      showToast(`Gagal backup: ${err.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  const handleRestoreFile = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const ok = await confirmAction({
      title: 'Pulihkan Konfigurasi dari Backup?',
      message: `Konfigurasi saat ini (alias perangkat, jadwal, DNS filter, voucher, webhook) akan ditimpa dengan isi "${file.name}".`,
      confirmText: 'Ya, Restore Sekarang',
      variant: 'warning'
    });
    if (!ok) {
      e.target.value = '';
      return;
    }

    setIsBusy(true);
    try {
      const text = await file.text();
      const json = JSON.parse(text);
      const res = await advancedApi.restoreBackupFull(json);
      showToast(res?.message || 'Konfigurasi berhasil dipulihkan!', 'success');
      refreshData();
    } catch (err) {
      showToast(`Gagal restore: ${err.message}`, 'rose');
    } finally {
      setIsBusy(false);
      e.target.value = '';
    }
  };

  const handleRevokeOthers = async () => {
    const ok = await confirmAction({
      title: 'Keluarkan Semua Perangkat Admin Lain?',
      message: 'Seluruh sesi login admin pada HP atau browser lain akan dicabut segera.',
      confirmText: 'Keluarkan Sesi Lain',
      variant: 'danger'
    });
    if (!ok) return;
    try {
      const res = await authApi.revokeOtherSessions();
      showToast(res?.message || 'Sesi lain berhasil dicabut.', 'success');
      loadAll();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleSaveAllowlist = async (e) => {
    e.preventDefault();
    setIsBusy(true);
    try {
      const allowed_ips = allowedIpsText
        .split(/[\n,]+/)
        .map((s) => s.trim())
        .filter(Boolean);
      await advancedApi.setIpAllowlist({ enabled: allowlistEnabled, allowed_ips });
      showToast('Pengaturan Allowlist IP Admin berhasil disimpan!', 'success');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'systemBackup'}
      onClose={() => setActiveModal(null)}
      title="Sistem Server, Allowlist IP & Backup Cloud"
      subtitle="Telemetri resource Raspberry Pi, pembatasan IP aksi kritis, backup JSON & sesi admin"
      icon={<HardDriveDownload className="w-5 h-5 text-emerald-400" />}
      maxWidth="max-w-xl"
    >
      {loadError && (
        <div className="p-3 rounded-2xl bg-rose-500/10 border border-rose-500/30 flex items-center justify-between gap-2 text-xs text-rose-300">
          <span className="flex items-center gap-1.5"><AlertTriangle className="w-4 h-4" /> {loadError}</span>
          <button
            type="button"
            onClick={loadAll}
            className="px-2.5 py-1 rounded-xl bg-rose-500/20 hover:bg-rose-500/30 text-white font-bold flex items-center gap-1"
          >
            <RefreshCw className={`w-3 h-3 ${isLoadingData ? 'animate-spin' : ''}`} /> Coba Lagi
          </button>
        </div>
      )}

      {/* 1. Raspberry Pi / Container Resource Monitor */}
      {metrics && (
        <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-sky-400 flex items-center gap-1.5">
              <Cpu className="w-4 h-4" /> Telemetri Resource Server / Raspberry Pi
            </span>
            <button onClick={loadAll} className="text-[10px] text-slate-400 hover:text-white flex items-center gap-1">
              <RefreshCw className={`w-3 h-3 ${isLoadingData ? 'animate-spin' : ''}`} /> Refresh
            </button>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 font-mono text-[11px]">
            <div className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800">
              <span className="text-[9px] text-slate-500 block">UPTIME</span>
              <b className="text-white">{metrics.uptime_formatted || '-'}</b>
            </div>
            <div className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800">
              <span className="text-[9px] text-slate-500 block">SUHU CPU</span>
              <b className={metrics.cpu_temp_c > 70 ? 'text-rose-400' : 'text-emerald-400'}>
                {metrics.cpu_temp_c !== null && metrics.cpu_temp_c !== undefined ? `${metrics.cpu_temp_c} °C` : '-'}
              </b>
            </div>
            <div className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800">
              <span className="text-[9px] text-slate-500 block">RAM PROSES</span>
              <b className="text-sky-400">{metrics.memory?.rss_mb ? `${metrics.memory.rss_mb} MB` : '-'}</b>
            </div>
            <div className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800">
              <span className="text-[9px] text-slate-500 block">LOAD AVG</span>
              <b className="text-indigo-400">{Array.isArray(metrics.load_avg) ? metrics.load_avg[0] : '-'}</b>
            </div>
          </div>
        </div>
      )}

      {/* 1b. End-to-End System Health Check */}
      <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3 text-xs">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-emerald-400" />
            <div>
              <span className="font-bold text-white block">Diagnostik Sistem End-to-End</span>
              <span className="text-[10px] text-slate-400">Uji koneksi VPS, Pi Agent, Router Huawei, DNS Proxy & Interceptor</span>
            </div>
          </div>
          <button
            type="button"
            onClick={handleRunHealthCheck}
            disabled={isCheckingHealth}
            className="px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-bold flex items-center gap-1.5 shrink-0"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isCheckingHealth ? 'animate-spin' : ''}`} />
            {isCheckingHealth ? 'Menguji...' : 'Jalankan Uji'}
          </button>
        </div>
        {healthReport && (
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            {Object.entries(healthReport.checks || {}).map(([key, item]) => (
              <div key={key} className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800">
                <span className="text-[9px] text-slate-400 uppercase block">{key.replace(/_/g, ' ')}</span>
                <b className={item?.ok || item?.reachable ? 'text-emerald-400' : 'text-amber-400'}>
                  {item?.detail || (item?.checked ? (item?.reachable ? 'Online' : 'Offline') : item?.mode || '-')}
                </b>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 2. Admin IP Allowlist for Critical Actions */}
      <form onSubmit={handleSaveAllowlist} className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3 text-xs">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Lock className="w-4 h-4 text-amber-400" />
            <div>
              <span className="font-bold text-white block">Allowlist IP Admin (Aksi Kritis)</span>
              <span className="text-[10px] text-slate-400">Batasi reboot, ONT LOID, port forward & DMZ hanya dari IP/CIDR tepercaya</span>
            </div>
          </div>
          <input
            type="checkbox"
            checked={allowlistEnabled}
            onChange={(e) => setAllowlistEnabled(e.target.checked)}
            className="w-4 h-4 accent-amber-500 rounded shrink-0"
          />
        </div>
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={allowedIpsText}
            onChange={(e) => setAllowedIpsText(e.target.value)}
            placeholder="192.168.100.0/24, 127.0.0.1"
            className="flex-1 bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs font-mono text-white"
          />
          <button
            type="submit"
            disabled={isBusy}
            className="px-3.5 py-2 rounded-xl bg-amber-600 hover:bg-amber-500 text-white font-bold flex items-center gap-1 shrink-0"
          >
            <Save className="w-3.5 h-3.5" /> Simpan
          </button>
        </div>
      </form>

      {/* 3. Cloud Backup & Restore */}
      <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
        <span className="text-xs font-bold text-white block">Cadangan & Pemulihan Konfigurasi (JSON)</span>
        <div className="grid grid-cols-2 gap-2.5">
          <button
            onClick={handleDownloadBackup}
            disabled={isBusy}
            className="py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold flex items-center justify-center gap-1.5"
          >
            <HardDriveDownload className="w-4 h-4" /> Unduh Backup
          </button>
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={isBusy}
            className="py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-xs font-bold flex items-center justify-center gap-1.5"
          >
            <Upload className="w-4 h-4 text-sky-400" /> Restore JSON
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".json,application/json"
            onChange={handleRestoreFile}
            className="hidden"
          />
        </div>
      </div>

      {/* 4. Active Admin Sessions */}
      <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-bold text-white flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-sky-400" /> Sesi Admin Aktif ({sessions.length})
          </span>
          {sessions.length > 1 && (
            <button
              onClick={handleRevokeOthers}
              className="px-2.5 py-1 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-[10px] font-bold flex items-center gap-1"
            >
              <LogOut className="w-3 h-3" /> Keluarkan Sesi Lain
            </button>
          )}
        </div>

        <div className="space-y-2 max-h-44 overflow-y-auto pr-1">
          {sessions.length > 0 ? sessions.map((s, idx) => (
            <div key={s.id || idx} className="p-2.5 rounded-xl bg-slate-900/70 border border-slate-800 flex items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2.5 overflow-hidden">
                <Monitor className="w-4 h-4 text-slate-400 shrink-0" />
                <div className="overflow-hidden">
                  <div className="flex items-center gap-1.5">
                    <span className="font-mono font-bold text-white">{s.ip || 'unknown'}</span>
                    {s.current && (
                      <span className="px-1.5 py-0.2 rounded text-[9px] font-bold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                        Perangkat Ini
                      </span>
                    )}
                  </div>
                  <span className="text-[10px] text-slate-400 block truncate">{s.user_agent || 'Browser'}</span>
                </div>
              </div>
              <span className="text-[10px] font-mono text-slate-500 shrink-0">#{s.id}</span>
            </div>
          )) : (
            <div className="text-center py-4 text-xs text-slate-500">
              {isLoadingData ? 'Memuat daftar sesi...' : 'Tidak ada sesi aktif tercatat.'}
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}
