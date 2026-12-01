// frontend/src/components/modals/SpeedtestModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Gauge, ArrowDownToLine, ArrowUpToLine, RotateCw, Globe, History, TrendingUp, Clock, Save } from 'lucide-react';
import { routerApi } from '../../api/routerApi';
import { advancedApi } from '../../api/advancedApi';
import { formatSpeed } from '../../utils/formatters';

function SpeedSparkline({ history }) {
  if (!history || history.length < 2) return null;
  const pts = [...history].slice(-10);
  const maxVal = Math.max(10, ...pts.map((p) => Math.max(p.download_mbps || 0, p.upload_mbps || 0)));
  const w = 320;
  const h = 72;
  const stepX = w / Math.max(1, pts.length - 1);

  const dlPoints = pts.map((p, i) => `${(i * stepX).toFixed(1)},${(h - ((p.download_mbps || 0) / maxVal) * (h - 12) - 6).toFixed(1)}`).join(' ');
  const ulPoints = pts.map((p, i) => `${(i * stepX).toFixed(1)},${(h - ((p.upload_mbps || 0) / maxVal) * (h - 12) - 6).toFixed(1)}`).join(' ');

  return (
    <div className="p-3 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-1.5">
      <div className="flex items-center justify-between text-[10px] font-bold text-slate-400">
        <span className="flex items-center gap-1"><TrendingUp className="w-3 h-3 text-sky-400" /> Grafik Tren Kecepatan</span>
        <div className="flex items-center gap-2.5">
          <span className="text-sky-400">● Download</span>
          <span className="text-indigo-400">● Upload</span>
        </div>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-18 overflow-visible">
        <polyline fill="none" stroke="#38bdf8" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" points={dlPoints} />
        <polyline fill="none" stroke="#818cf8" strokeWidth="2" strokeDasharray="4 3" strokeLinecap="round" strokeLinejoin="round" points={ulPoints} />
      </svg>
    </div>
  );
}

export function SpeedtestModal() {
  const { activeModal, setActiveModal, routerData, showToast, refreshData } = useApp();
  const [isRunning, setIsRunning] = useState(false);
  const [history, setHistory] = useState([]);
  const [schedEnabled, setSchedEnabled] = useState(false);
  const [schedTime, setSchedTime] = useState('03:00');

  const speed = routerData?.speedtest || { download_mbps: 0, upload_mbps: 0, ping_ms: 0, isp: '-' };

  const fetchHistory = async () => {
    try {
      const [data, sched] = await Promise.all([
        routerApi.getSpeedtestHistory(),
        advancedApi.getSpeedtestSchedule().catch(() => null)
      ]);
      if (Array.isArray(data)) setHistory(data);
      if (sched) {
        setSchedEnabled(Boolean(sched.enabled));
        if (sched.time) setSchedTime(sched.time);
      }
    } catch (e) {
      console.warn('Failed to load speed history:', e);
    }
  };

  const handleSaveSchedule = async () => {
    try {
      await advancedApi.setSpeedtestSchedule({ enabled: schedEnabled, time: schedTime });
      showToast(`Jadwal Speedtest harian ${schedEnabled ? `aktif (${schedTime} WIB)` : 'dinonaktifkan'}!`, 'success');
    } catch (e) {
      showToast(`Gagal simpan jadwal: ${e.message}`, 'rose');
    }
  };

  useEffect(() => {
    if (activeModal === 'speedtest') {
      fetchHistory();
    }
  }, [activeModal]);

  const handleRunSpeedtest = async () => {
    setIsRunning(true);
    try {
      showToast('Memulai uji kecepatan speedtest Ookla di Raspberry Pi (±30 detik)...', 'info');
      await routerApi.runSpeedtest();
      showToast('Uji kecepatan selesai!', 'success');
      fetchHistory();
      refreshData();
    } catch (e) {
      showToast(`Gagal uji speedtest: ${e.message}`, 'rose');
    } finally {
      setIsRunning(false);
    }
  };

  const recentHistory = [...history].slice(-6).reverse();

  return (
    <Modal
      isOpen={activeModal === 'speedtest'}
      onClose={() => setActiveModal(null)}
      title="Uji Kecepatan Internet"
      subtitle="Pengujian Bandwidth Riil Menggunakan Speedtest CLI di Raspberry Pi"
      icon={<Gauge className="w-5 h-5 text-amber-400" />}
      maxWidth="max-w-lg"
    >
      <div className="grid grid-cols-3 gap-2.5">
        <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800 text-center">
          <div className="flex items-center justify-center gap-1 text-slate-400 text-[10px] font-bold uppercase mb-1">
            <ArrowDownToLine className="w-3.5 h-3.5 text-sky-400" />
            <span>Download</span>
          </div>
          <span className="text-xl font-black text-sky-400 font-mono block">
            {formatSpeed(speed.download_mbps)}
          </span>
        </div>

        <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800 text-center">
          <div className="flex items-center justify-center gap-1 text-slate-400 text-[10px] font-bold uppercase mb-1">
            <ArrowUpToLine className="w-3.5 h-3.5 text-indigo-400" />
            <span>Upload</span>
          </div>
          <span className="text-xl font-black text-indigo-400 font-mono block">
            {formatSpeed(speed.upload_mbps)}
          </span>
        </div>

        <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800 text-center">
          <div className="text-slate-400 text-[10px] font-bold uppercase mb-1">Ping</div>
          <span className="text-xl font-black text-emerald-400 font-mono block">
            {speed.ping_ms ? `${Number(speed.ping_ms).toFixed(1)} ms` : '--'}
          </span>
        </div>
      </div>

      <div className="p-3.5 rounded-2xl bg-slate-950/60 border border-slate-800 flex items-center justify-between text-xs text-slate-400">
        <span className="flex items-center gap-1.5">
          <Globe className="w-3.5 h-3.5 text-amber-400" /> ISP / Server Terdeteksi
        </span>
        <span className="font-semibold text-white">{speed.isp || speed.server || '-'}</span>
      </div>

      <SpeedSparkline history={history} />

      {/* Daily Scheduled Speedtest */}
      <div className="p-3.5 rounded-2xl bg-slate-950/70 border border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs">
        <label className="flex items-center gap-2 cursor-pointer">
          <input
            type="checkbox"
            checked={schedEnabled}
            onChange={(e) => setSchedEnabled(e.target.checked)}
            className="w-4 h-4 accent-amber-500 rounded"
          />
          <Clock className="w-3.5 h-3.5 text-amber-400" />
          <span className="font-bold text-slate-200">Uji Otomatis Harian</span>
        </label>
        <div className="flex items-center gap-2">
          <input
            type="time"
            value={schedTime}
            onChange={(e) => setSchedTime(e.target.value)}
            className="bg-slate-900 border border-slate-700 rounded-xl px-2.5 py-1 text-xs font-mono text-white"
          />
          <button
            type="button"
            onClick={handleSaveSchedule}
            className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-amber-300 font-bold flex items-center gap-1"
          >
            <Save className="w-3 h-3" /> Simpan
          </button>
        </div>
      </div>

      {/* Speedtest History List */}
      <div className="space-y-2">
        <span className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
          <History className="w-3.5 h-3.5 text-sky-400" /> Riwayat Uji Kecepatan Terakhir
        </span>
        <div className="space-y-1.5 max-h-40 overflow-y-auto pr-1">
          {recentHistory.length > 0 ? (
            recentHistory.map((h, idx) => (
              <div
                key={idx}
                className="p-2.5 rounded-xl bg-slate-950/50 border border-slate-800/80 flex items-center justify-between text-xs font-mono"
              >
                <div className="flex items-center gap-2.5">
                  <span className="text-[10px] text-slate-500">{h.time || h.timestamp || '-'}</span>
                  <span className="text-sky-400 font-bold">&darr; {formatSpeed(h.download_mbps)}</span>
                  <span className="text-indigo-400 font-bold">&uarr; {formatSpeed(h.upload_mbps)}</span>
                </div>
                <span className="text-slate-400 text-[10px]">{h.ping_ms ? `${h.ping_ms} ms` : ''}</span>
              </div>
            ))
          ) : (
            <div className="text-center py-4 text-xs text-slate-500">
              Belum ada riwayat uji kecepatan tercatat.
            </div>
          )}
        </div>
      </div>

      <button
        onClick={handleRunSpeedtest}
        disabled={isRunning}
        className="w-full py-3 rounded-2xl bg-gradient-to-r from-amber-600 to-amber-500 hover:from-amber-500 hover:to-amber-400 text-white font-bold text-xs sm:text-sm transition flex items-center justify-center gap-2 shadow-lg shadow-amber-600/30 active:scale-98"
      >
        <RotateCw className={`w-4 h-4 ${isRunning ? 'animate-spin' : ''}`} />
        <span>{isRunning ? 'Sedang Menguji Kecepatan...' : 'Mulai Uji Speedtest Sekarang'}</span>
      </button>
    </Modal>
  );
}
