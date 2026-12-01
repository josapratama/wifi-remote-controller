// frontend/src/components/modals/ActivityLogsModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { ScrollText, Trash2, Download, FileText, Activity, RefreshCw } from 'lucide-react';
import { routerApi } from '../../api/routerApi';

function TelemetryChart({ history }) {
  if (!history || history.length < 2) return null;
  const pts = history.slice(-20);
  const w = 360;
  const h = 76;
  const stepX = w / Math.max(1, pts.length - 1);

  const maxPing = Math.max(30, ...pts.map((p) => Number(p.ping_ms || 0)));
  const pingPoly = pts.map((p, i) => {
    const val = Number(p.ping_ms || 0);
    const y = h - (val / maxPing) * (h - 14) - 6;
    return `${(i * stepX).toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');

  return (
    <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-2">
      <div className="flex items-center justify-between text-[11px] font-bold">
        <span className="text-sky-400 flex items-center gap-1.5">
          <Activity className="w-3.5 h-3.5" /> Tren Latensi Ping ({pts.length} sampel)
        </span>
        <span className="text-[10px] font-mono text-slate-400">
          Terakhir: {pts[pts.length - 1]?.ping_ms ?? '-'} ms • RX {pts[pts.length - 1]?.rx_power ?? '-'} dBm
        </span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-20 overflow-visible">
        <polyline fill="none" stroke="#38bdf8" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" points={pingPoly} />
      </svg>
    </div>
  );
}

export function ActivityLogsModal() {
  const { activeModal, setActiveModal, showToast, confirmAction } = useApp();
  const [logs, setLogs] = useState([]);
  const [telemetry, setTelemetry] = useState([]);
  const [isLoading, setIsLoading] = useState(false);

  const loadData = async () => {
    setIsLoading(true);
    try {
      const [logRes, telRes] = await Promise.all([
        routerApi.getLogs().catch(() => []),
        routerApi.getTelemetryHistory().catch(() => [])
      ]);
      if (Array.isArray(logRes)) setLogs(logRes);
      if (Array.isArray(telRes)) setTelemetry(telRes);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (activeModal === 'logs') {
      loadData();
    }
  }, [activeModal]);

  const handleClear = async () => {
    const ok = await confirmAction({
      title: 'Bersihkan Semua Log Aktivitas?',
      message: 'Seluruh riwayat audit aktivitas yang tersimpan akan dihapus permanen.',
      confirmText: 'Ya, Bersihkan',
      variant: 'danger'
    });
    if (!ok) return;
    try {
      await routerApi.clearLogs();
      showToast('Log aktivitas dibersihkan.', 'info');
      loadData();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'logs'}
      onClose={() => setActiveModal(null)}
      title="Log Aktivitas, Telemetri & Laporan"
      subtitle="Audit keamanan admin, grafik ping/optik, serta unduh laporan resmi"
      icon={<ScrollText className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-2xl"
    >
      {/* Export Reports Row */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
        <a
          href="/api/reports/optic-pdf"
          target="_blank"
          rel="noreferrer"
          className="p-3 rounded-2xl bg-amber-500/10 hover:bg-amber-500/20 border border-amber-500/25 text-xs font-bold text-amber-300 flex items-center justify-center gap-1.5 transition"
        >
          <FileText className="w-3.5 h-3.5" /> Laporan Optik GPON
        </a>
        <a
          href="/api/reports/activity-csv"
          target="_blank"
          rel="noreferrer"
          className="p-3 rounded-2xl bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/25 text-xs font-bold text-emerald-300 flex items-center justify-center gap-1.5 transition"
        >
          <Download className="w-3.5 h-3.5" /> Export Aktivitas CSV
        </a>
        <a
          href="/api/reports/activity-html"
          target="_blank"
          rel="noreferrer"
          className="p-3 rounded-2xl bg-sky-500/10 hover:bg-sky-500/20 border border-sky-500/25 text-xs font-bold text-sky-300 flex items-center justify-center gap-1.5 transition"
        >
          <FileText className="w-3.5 h-3.5" /> Laporan HTML Cetak
        </a>
      </div>

      {/* Telemetry Sparkline */}
      <TelemetryChart history={telemetry} />

      {/* Logs Header */}
      <div className="flex items-center justify-between">
        <span className="text-xs font-bold text-slate-300">Riwayat Audit Sistem ({logs.length})</span>
        <div className="flex items-center gap-2">
          <button
            onClick={loadData}
            disabled={isLoading}
            className="px-2.5 py-1 rounded-xl bg-slate-800 hover:bg-slate-700 text-sky-400 text-[11px] font-bold flex items-center gap-1"
          >
            <RefreshCw className={`w-3 h-3 ${isLoading ? 'animate-spin' : ''}`} /> Refresh
          </button>
          <button
            onClick={handleClear}
            className="px-2.5 py-1 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-[11px] font-bold flex items-center gap-1"
          >
            <Trash2 className="w-3 h-3" /> Bersihkan
          </button>
        </div>
      </div>

      {/* Logs List */}
      <div className="space-y-1.5 max-h-60 overflow-y-auto pr-1">
        {logs.length > 0 ? logs.map((l, idx) => (
          <div key={l.id || idx} className="p-2.5 rounded-xl bg-slate-950/70 border border-slate-800/80 flex items-start justify-between gap-2 text-xs">
            <div className="overflow-hidden">
              <span className="text-[10px] font-bold uppercase text-sky-400 mr-1.5">[{l.type || 'info'}]</span>
              <span className="text-slate-200">{l.message}</span>
            </div>
            <span className="text-[10px] font-mono text-slate-500 shrink-0">{l.time}</span>
          </div>
        )) : (
          <div className="text-center py-6 text-xs text-slate-500">Belum ada log aktivitas tercatat.</div>
        )}
      </div>
    </Modal>
  );
}
