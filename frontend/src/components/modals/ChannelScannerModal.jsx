// frontend/src/components/modals/ChannelScannerModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Radio, RefreshCw } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function ChannelScannerModal() {
  const { activeModal, setActiveModal, showToast } = useApp();
  const [channels, setChannels] = useState([]);
  const [current2g, setCurrent2g] = useState(0);
  const [current5g, setCurrent5g] = useState(0);
  const [bestChannel, setBestChannel] = useState(0);
  const [recommendation, setRecommendation] = useState('');
  const [isScanning, setIsScanning] = useState(false);

  const parseAnalysis = (data) => {
    if (!data) return;
    setCurrent2g(Number(data.current_2g || 0));
    setCurrent5g(Number(data.current_5g || 0));
    setBestChannel(Number(data.recommended_2g || data.recommended_channel || 0));
    setRecommendation(data.recommendation || '');

    if (Array.isArray(data.channels) && data.channels.length > 0) {
      setChannels(data.channels);
      return;
    }

    const cong = data.congestion_2g;
    if (cong && typeof cong === 'object') {
      const entries = Object.entries(cong).map(([ch, count]) => {
        const aps = Number(count || 0);
        const utilization = Math.min(100, aps * 15);
        return { channel: Number(ch), aps, utilization };
      }).sort((a, b) => a.channel - b.channel);
      setChannels(entries);
    } else {
      setChannels([]);
    }
  };

  const fetchAnalysis = async () => {
    try {
      const data = await advancedApi.getChannelAnalysis();
      parseAnalysis(data);
    } catch (e) {
      console.warn('Channel analysis error:', e);
    }
  };

  useEffect(() => {
    if (activeModal === 'channelScanner') {
      fetchAnalysis();
    }
  }, [activeModal]);

  const handleScan = async () => {
    setIsScanning(true);
    try {
      showToast('Memindai frekuensi Wi-Fi sekitar via Raspberry Pi...', 'info');
      const res = await advancedApi.scanChannels();
      parseAnalysis(res);
      showToast('Pemindaian channel selesai!', 'success');
    } catch (err) {
      showToast(`Gagal scan: ${err.message}`, 'rose');
    } finally {
      setIsScanning(false);
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'channelScanner'}
      onClose={() => setActiveModal(null)}
      title="Analisis Kanal Wi-Fi & Spektrum"
      subtitle="Analisis interferensi frekuensi tetangga secara real-time dari Raspberry Pi"
      icon={<Radio className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-lg"
    >
      {/* Current & Recommended Channel Banner */}
      <div className="p-4 rounded-2xl bg-emerald-500/10 border border-emerald-500/25 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-emerald-500/20 text-emerald-400 flex items-center justify-center font-black font-mono text-sm shrink-0">
            {bestChannel > 0 ? bestChannel : '--'}
          </div>
          <div>
            <span className="text-xs font-bold text-white block">
              {bestChannel > 0 ? `Rekomendasi Channel 2.4G: Ch ${bestChannel}` : 'Belum Dipindai'}
            </span>
            <span className="text-[10px] text-emerald-300 leading-snug block">
              {recommendation || 'Tekan tombol Pindai Ulang untuk membaca kepadatan spektrum sekitar.'}
            </span>
          </div>
        </div>
        <div className="text-right font-mono text-[10px] text-slate-400 shrink-0">
          <div>2.4G: <b className="text-white">{current2g || '-'}</b></div>
          <div>5G: <b className="text-white">{current5g || '-'}</b></div>
        </div>
      </div>

      {/* Channel Bars */}
      <div className="space-y-2.5">
        <span className="text-xs font-bold text-slate-300 block">Kepadatan Kanal Terdeteksi</span>
        <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
          {channels.length > 0 ? (
            channels.map((c) => {
              const isBest = bestChannel > 0 && c.channel === bestChannel;
              const isCurrent = current2g > 0 && c.channel === current2g;
              let barColor = 'bg-emerald-500';
              if (c.utilization > 70) barColor = 'bg-rose-500';
              else if (c.utilization > 40) barColor = 'bg-amber-500';

              return (
                <div key={c.channel} className="p-3 rounded-2xl bg-slate-950/60 border border-slate-800 space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <div className="flex items-center gap-1.5">
                      <span className="font-bold text-white font-mono">Channel {c.channel}</span>
                      {isCurrent && (
                        <span className="text-[9px] font-bold text-sky-400 bg-sky-500/10 px-1.5 py-0.2 rounded border border-sky-500/20">
                          Aktif
                        </span>
                      )}
                      {isBest && (
                        <span className="text-[9px] font-bold text-emerald-400 bg-emerald-500/10 px-1.5 py-0.2 rounded border border-emerald-500/20">
                          Terbaik
                        </span>
                      )}
                    </div>
                    <span className="text-[10px] text-slate-400 font-mono">
                      {c.aps} AP Terdeteksi ({c.utilization}%)
                    </span>
                  </div>
                  <div className="w-full h-2 rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${barColor}`}
                      style={{ width: `${Math.max(4, c.utilization)}%` }}
                    />
                  </div>
                </div>
              );
            })
          ) : (
            <div className="p-6 text-center rounded-2xl bg-slate-950/40 border border-slate-800 text-xs text-slate-400">
              Belum ada data pemindaian kanal. Klik tombol di bawah untuk memindai spektrum Wi-Fi sekitar Anda.
            </div>
          )}
        </div>
      </div>

      <button
        onClick={handleScan}
        disabled={isScanning}
        className="w-full py-3 rounded-2xl bg-sky-600 hover:bg-sky-500 text-white font-bold text-xs sm:text-sm transition flex items-center justify-center gap-2 shadow-lg shadow-sky-600/30 active:scale-98"
      >
        <RefreshCw className={`w-4 h-4 ${isScanning ? 'animate-spin' : ''}`} />
        <span>{isScanning ? 'Sedang Memindai Frekuensi...' : 'Pindai Ulang Kanal Sekarang'}</span>
      </button>
    </Modal>
  );
}
