// frontend/src/components/modals/IncidentQuarantineModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { ShieldAlert, CheckCircle2, RefreshCw, Satellite, History, Trash2, Save, Download, FileText } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function IncidentQuarantineModal() {
  const { activeModal, setActiveModal, showToast, refreshData, confirmAction } = useApp();
  const [tab, setTab] = useState('quarantine'); // 'quarantine' | 'failover' | 'incidents'

  // Quarantine state
  const [qEnabled, setQEnabled] = useState(false);
  const [knownCount, setKnownCount] = useState(0);
  const [quarantined, setQuarantined] = useState([]);

  // Failover state
  const [foEnabled, setFoEnabled] = useState(false);
  const [failThreshold, setFailThreshold] = useState(3);
  const [autoFailback, setAutoFailback] = useState(true);
  const [failedOver, setFailedOver] = useState(false);

  // Incidents state
  const [incidents, setIncidents] = useState([]);
  const [isBusy, setIsBusy] = useState(false);

  const loadAll = async () => {
    try {
      const [qRes, foRes, incRes] = await Promise.all([
        advancedApi.getQuarantine().catch(() => null),
        advancedApi.getFailoverConfig().catch(() => null),
        advancedApi.getIncidents().catch(() => [])
      ]);
      if (qRes) {
        setQEnabled(Boolean(qRes.enabled));
        setKnownCount(Array.isArray(qRes.known_macs) ? qRes.known_macs.length : 0);
        setQuarantined(Array.isArray(qRes.quarantined) ? qRes.quarantined : []);
      }
      if (foRes) {
        setFoEnabled(Boolean(foRes.enabled));
        setFailThreshold(Number(foRes.fail_threshold || 3));
        setAutoFailback(Boolean(foRes.auto_failback ?? true));
        setFailedOver(Boolean(foRes.failed_over_to_starlink));
      }
      if (Array.isArray(incRes)) setIncidents(incRes);
    } catch (e) {
      console.warn('Load protection data error:', e);
    }
  };

  useEffect(() => {
    if (activeModal === 'incidents') {
      loadAll();
    }
  }, [activeModal]);

  const handleToggleQuarantine = async () => {
    const next = !qEnabled;
    setIsBusy(true);
    try {
      await advancedApi.setQuarantine(next);
      setQEnabled(next);
      showToast(`Smart Auto-Quarantine ${next ? 'diaktifkan' : 'dinonaktifkan'}!`, 'success');
      loadAll();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  const handleApproveDevice = async (mac) => {
    setIsBusy(true);
    try {
      const res = await advancedApi.approveQuarantine(mac);
      showToast(res?.message || `Perangkat ${mac} disetujui!`, 'success');
      loadAll();
      refreshData();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  const handleSaveFailover = async (e) => {
    e.preventDefault();
    setIsBusy(true);
    try {
      await advancedApi.setFailoverConfig({
        enabled: foEnabled,
        fail_threshold: Number(failThreshold),
        auto_failback: autoFailback
      });
      showToast('Konfigurasi Hybrid Auto-Failover disimpan!', 'success');
      loadAll();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  const handleClearIncidents = async () => {
    const ok = await confirmAction({
      title: 'Hapus Semua Riwayat Insiden?',
      message: 'Catatan timeline gangguan internet, redaman fiber, dan failover akan dihapus.',
      confirmText: 'Ya, Bersihkan',
      variant: 'danger'
    });
    if (!ok) return;
    try {
      await advancedApi.clearIncidents();
      setIncidents([]);
      showToast('Riwayat insiden dibersihkan.', 'info');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'incidents'}
      onClose={() => setActiveModal(null)}
      title="Karantina Otomatis, Failover & Riwayat Insiden"
      subtitle="Proteksi perangkat asing, pemicu otomatis IndiHome ke Starlink, dan timeline uptime"
      icon={<ShieldAlert className="w-5 h-5 text-amber-400" />}
      maxWidth="max-w-2xl"
    >
      {/* Tabs */}
      <div className="grid grid-cols-3 gap-1 p-1 rounded-2xl bg-slate-950/80 border border-slate-800 text-xs font-bold">
        <button
          onClick={() => setTab('quarantine')}
          className={`py-2 rounded-xl transition ${tab === 'quarantine' ? 'bg-amber-600 text-white' : 'text-slate-400 hover:text-white'}`}
        >
          Karantina ({quarantined.length})
        </button>
        <button
          onClick={() => setTab('failover')}
          className={`py-2 rounded-xl transition ${tab === 'failover' ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-white'}`}
        >
          Auto-Failover
        </button>
        <button
          onClick={() => setTab('incidents')}
          className={`py-2 rounded-xl transition ${tab === 'incidents' ? 'bg-sky-600 text-white' : 'text-slate-400 hover:text-white'}`}
        >
          Insiden ({incidents.length})
        </button>
      </div>

      {/* TAB 1: Smart Auto-Quarantine */}
      {tab === 'quarantine' && (
        <div className="space-y-4">
          <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 flex items-center justify-between gap-3">
            <div>
              <span className="text-xs font-bold text-white block">Karantina Otomatis Perangkat Baru Tak Dikenal</span>
              <span className="text-[11px] text-slate-400 block mt-0.5">
                Blokir otomatis MAC baru sampai Anda menyetujuinya. ({knownCount} perangkat terpercaya terdaftar)
              </span>
            </div>
            <button
              onClick={handleToggleQuarantine}
              disabled={isBusy}
              className={`px-4 py-2 rounded-xl text-xs font-bold shrink-0 transition ${
                qEnabled
                  ? 'bg-emerald-600 hover:bg-emerald-500 text-white'
                  : 'bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700'
              }`}
            >
              {qEnabled ? 'Aktif' : 'Nonaktif'}
            </button>
          </div>

          <div className="space-y-2">
            <span className="text-xs font-bold text-slate-300">Menunggu Persetujuan Admin</span>
            {quarantined.length > 0 ? (
              <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                {quarantined.map((q) => (
                  <div key={q.mac} className="p-3 rounded-2xl bg-amber-950/20 border border-amber-500/30 flex items-center justify-between gap-2 text-xs">
                    <div>
                      <span className="font-bold text-white block">{q.name || 'Perangkat Asing'}</span>
                      <span className="text-[10px] font-mono text-slate-400">{q.mac} • {q.ip} • {q.detected_at}</span>
                    </div>
                    <button
                      onClick={() => handleApproveDevice(q.mac)}
                      disabled={isBusy}
                      className="px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold flex items-center gap-1 shrink-0"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" /> Setujui
                    </button>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-6 text-center rounded-2xl bg-slate-950/50 border border-slate-800 text-xs text-slate-500">
                Tidak ada perangkat asing yang sedang dikarantina.
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: Hybrid Auto-Failover */}
      {tab === 'failover' && (
        <form onSubmit={handleSaveFailover} className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-4 text-xs">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Satellite className="w-5 h-5 text-indigo-400 shrink-0" />
              <div>
                <span className="font-bold text-white block">Pemicu Otomatis IndiHome &rarr; Starlink (Mode Hybrid)</span>
                <span className="text-[10px] text-slate-400">
                  Saat mode Hybrid aktif & IndiHome RTO berturut-turut, alihkan otomatis ke Starlink + kirim alert Telegram.
                </span>
              </div>
            </div>
            <input
              type="checkbox"
              checked={foEnabled}
              onChange={(e) => setFoEnabled(e.target.checked)}
              className="w-4 h-4 accent-indigo-500 rounded shrink-0"
            />
          </div>

          {failedOver && (
            <div className="p-3 rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-300 font-semibold">
              🛰️ Status Saat Ini: Sedang dalam mode Failover Starlink!
            </div>
          )}

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-[10px] font-bold text-slate-400 uppercase block mb-1">
                Ambang Batas Gagal Ping (Kali)
              </label>
              <input
                type="number"
                min="1"
                max="20"
                value={failThreshold}
                onChange={(e) => setFailThreshold(Number(e.target.value))}
                className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono"
              />
            </div>

            <label className="flex items-center gap-2 p-3 rounded-xl bg-slate-900 border border-slate-800 cursor-pointer self-end">
              <input
                type="checkbox"
                checked={autoFailback}
                onChange={(e) => setAutoFailback(e.target.checked)}
                className="accent-emerald-500 rounded"
              />
              <span className="text-slate-300 font-semibold">Auto-Failback saat pulih</span>
            </label>
          </div>

          <button
            type="submit"
            disabled={isBusy}
            className="w-full py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold flex items-center justify-center gap-1.5"
          >
            <Save className="w-3.5 h-3.5" /> Simpan Pengaturan Failover
          </button>
        </form>
      )}

      {/* TAB 3: Uptime & Incident Timeline */}
      {tab === 'incidents' && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
              <History className="w-4 h-4 text-sky-400" /> Timeline Gangguan & Uptime
            </span>
            <div className="flex items-center gap-1.5 flex-wrap">
              <a
                href="/api/incidents/export-csv"
                target="_blank"
                rel="noreferrer"
                className="px-2.5 py-1 rounded-xl bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/30 text-emerald-300 text-[11px] font-bold flex items-center gap-1"
              >
                <Download className="w-3 h-3" /> CSV
              </a>
              <a
                href="/api/incidents/export-html"
                target="_blank"
                rel="noreferrer"
                className="px-2.5 py-1 rounded-xl bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/30 text-amber-300 text-[11px] font-bold flex items-center gap-1"
              >
                <FileText className="w-3 h-3" /> Cetak PDF
              </a>
              <button
                onClick={loadAll}
                className="px-2.5 py-1 rounded-xl bg-slate-800 hover:bg-slate-700 text-sky-400 text-[11px] font-bold flex items-center gap-1"
              >
                <RefreshCw className="w-3 h-3" /> Refresh
              </button>
              <button
                onClick={handleClearIncidents}
                className="px-2.5 py-1 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-[11px] font-bold flex items-center gap-1"
              >
                <Trash2 className="w-3 h-3" /> Bersihkan
              </button>
            </div>
          </div>

          <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
            {incidents.length > 0 ? incidents.map((inc) => (
              <div
                key={inc.id}
                className={`p-3 rounded-2xl border text-xs ${
                  inc.status === 'active'
                    ? 'bg-rose-950/20 border-rose-500/35'
                    : 'bg-slate-950/70 border-slate-800'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-white">{inc.title}</span>
                  <span className={`px-2 py-0.5 rounded-full text-[9px] font-bold uppercase ${
                    inc.status === 'active'
                      ? 'bg-rose-500/20 text-rose-300 border border-rose-500/30'
                      : 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                  }`}>
                    {inc.status === 'active' ? 'BERLANGSUNG' : 'SELESAI'}
                  </span>
                </div>
                <p className="text-[11px] text-slate-400 mt-1">{inc.detail}</p>
                <div className="flex items-center justify-between text-[10px] font-mono text-slate-500 mt-1.5">
                  <span>Mulai: {inc.started_at}</span>
                  {inc.resolved_at && <span>Selesai: {inc.resolved_at} ({inc.duration_sec}d)</span>}
                </div>
              </div>
            )) : (
              <div className="p-8 text-center rounded-2xl bg-slate-950/50 border border-slate-800 text-xs text-slate-500">
                Belum ada insiden gangguan tercatat. Jaringan berjalan stabil 100%.
              </div>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}
