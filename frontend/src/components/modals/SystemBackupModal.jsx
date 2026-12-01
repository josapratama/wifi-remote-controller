// frontend/src/components/modals/SystemBackupModal.jsx
import React, { useState, useEffect, useRef } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { HardDriveDownload, Upload, ShieldCheck, LogOut, Monitor } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';
import { authApi } from '../../api/client';

export function SystemBackupModal() {
  const { activeModal, setActiveModal, showToast, refreshData, confirmAction } = useApp();
  const [sessions, setSessions] = useState([]);
  const [isBusy, setIsBusy] = useState(false);
  const fileInputRef = useRef(null);

  const loadSessions = async () => {
    try {
      const res = await authApi.getSessions();
      if (Array.isArray(res?.sessions)) setSessions(res.sessions);
    } catch (e) {
      console.warn('Sessions error:', e);
    }
  };

  useEffect(() => {
    if (activeModal === 'systemBackup') {
      loadSessions();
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
      loadSessions();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'systemBackup'}
      onClose={() => setActiveModal(null)}
      title="Backup Cloud & Manajemen Sesi Login"
      subtitle="Cadangkan/pulihkan seluruh konfigurasi controller serta pantau perangkat yang sedang login"
      icon={<HardDriveDownload className="w-5 h-5 text-emerald-400" />}
      maxWidth="max-w-lg"
    >
      {/* 1. Cloud Backup & Restore */}
      <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
        <span className="text-xs font-bold text-white block">Cadangan & Pemulihan Konfigurasi (JSON)</span>
        <p className="text-[11px] text-slate-400 leading-relaxed">
          Mencakup alias nama perangkat, jadwal tidur, DNS AdBlock, Local DNS, Eco Mode, Voucher, dan konfigurasi Webhook.
        </p>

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

      {/* 2. Active Admin Sessions */}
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

        <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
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
            <div className="text-center py-4 text-xs text-slate-500">Memuat daftar sesi aktif...</div>
          )}
        </div>
      </div>
    </Modal>
  );
}
