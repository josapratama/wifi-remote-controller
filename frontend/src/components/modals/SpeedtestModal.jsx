// frontend/src/components/modals/SpeedtestModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Gauge, ArrowDownToLine, ArrowUpToLine, RotateCw, Globe, History, Calendar } from 'lucide-react';
import { routerApi } from '../../api/routerApi';
import { formatSpeed } from '../../utils/formatters';

export function SpeedtestModal() {
  const { activeModal, setActiveModal, routerData, showToast, refreshData } = useApp();
  const [isRunning, setIsRunning] = useState(false);
  const [history, setHistory] = useState([]);

  const speed = routerData?.speedtest || { download_mbps: 0, upload_mbps: 0, ping_ms: 0, server: 'Jakarta' };

  const fetchHistory = async () => {
    try {
      const data = await routerApi.getSpeedtestHistory();
      if (Array.isArray(data)) setHistory(data.slice(-5).reverse());
    } catch (e) {
      console.warn('Failed to load speed history:', e);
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
      showToast('Memulai uji kecepatan speedtest Ookla di Raspberry Pi...', 'info');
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

  return (
    <Modal
      isOpen={activeModal === 'speedtest'}
      onClose={() => setActiveModal(null)}
      title="Uji Kecepatan Internet"
      subtitle="Pengujian Bandwidth Riil Menggunakan Speedtest CLI di Raspberry Pi"
      icon={<Gauge className="w-5 h-5 text-amber-400" />}
      maxWidth="max-w-lg"
    >
      <div className="grid grid-cols-2 gap-3">
        <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 text-center">
          <div className="flex items-center justify-center gap-1.5 text-slate-400 text-[10px] font-bold uppercase mb-1">
            <ArrowDownToLine className="w-3.5 h-3.5 text-sky-400" />
            <span>Download</span>
          </div>
          <span className="text-2xl font-black text-sky-400 font-mono block">
            {formatSpeed(speed.download_mbps)}
          </span>
          <span className="text-[10px] text-slate-500">Kecepatan Unduh</span>
        </div>

        <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 text-center">
          <div className="flex items-center justify-center gap-1.5 text-slate-400 text-[10px] font-bold uppercase mb-1">
            <ArrowUpToLine className="w-3.5 h-3.5 text-indigo-400" />
            <span>Upload</span>
          </div>
          <span className="text-2xl font-black text-indigo-400 font-mono block">
            {formatSpeed(speed.upload_mbps)}
          </span>
          <span className="text-[10px] text-slate-500">Kecepatan Unggah</span>
        </div>
      </div>

      <div className="p-3.5 rounded-2xl bg-slate-950/60 border border-slate-800 flex items-center justify-between text-xs text-slate-400">
        <span className="flex items-center gap-1.5">
          <Globe className="w-3.5 h-3.5 text-amber-400" /> Server Terdekat
        </span>
        <span className="font-semibold text-white">{speed.server || 'Telkom Indonesia (Jakarta)'}</span>
      </div>

      {/* Speedtest History List */}
      <div className="space-y-2">
        <span className="text-xs font-bold text-slate-300 flex items-center gap-1.5">
          <History className="w-3.5 h-3.5 text-sky-400" /> Riwayat Uji Kecepatan Terakhir
        </span>
        <div className="space-y-1.5 max-h-40 overflow-y-auto pr-1">
          {history.length > 0 ? (
            history.map((h, idx) => (
              <div
                key={idx}
                className="p-2.5 rounded-xl bg-slate-950/50 border border-slate-800/80 flex items-center justify-between text-xs font-mono"
              >
                <div className="flex items-center gap-2">
                  <span className="text-[10px] text-slate-500">{h.timestamp || 'Tadi'}</span>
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
