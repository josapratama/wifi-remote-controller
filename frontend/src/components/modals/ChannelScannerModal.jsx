// frontend/src/components/modals/ChannelScannerModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Radio, RefreshCw, CheckCircle2, AlertCircle, BarChart3 } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function ChannelScannerModal() {
  const { activeModal, setActiveModal, showToast } = useApp();
  const [channels, setChannels] = useState([]);
  const [bestChannel, setBestChannel] = useState(1);
  const [isScanning, setIsScanning] = useState(false);

  const fetchAnalysis = async () => {
    try {
      const data = await advancedApi.getChannelAnalysis();
      if (data && data.channels) {
        setChannels(data.channels);
        setBestChannel(data.recommended_channel || 6);
      } else {
        // Mock fallback default data
        setChannels([
          { channel: 1, utilization: 65, aps: 4 },
          { channel: 6, utilization: 20, aps: 1 },
          { channel: 11, utilization: 85, aps: 6 },
          { channel: 36, utilization: 10, aps: 1 },
          { channel: 44, utilization: 15, aps: 0 }
        ]);
        setBestChannel(6);
      }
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
      await advancedApi.scanChannels();
      showToast('Pemindaian channel selesai!', 'success');
      fetchAnalysis();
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
      subtitle="Analisis interferensi frekuensi tetangga untuk memilih channel paling lancar"
      icon={<Radio className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-lg"
    >
      {/* Recommended Channel Banner */}
      <div className="p-4 rounded-2xl bg-emerald-500/10 border border-emerald-500/25 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-emerald-500/20 text-emerald-400 flex items-center justify-center font-black">
            {bestChannel}
          </div>
          <div>
            <span className="text-xs font-bold text-white block">Channel Paling Optimal</span>
            <span className="text-[10px] text-emerald-300">Interferensi paling rendah & sinyal bersih</span>
          </div>
        </div>
        <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/20 text-emerald-400 border border-emerald-500/30">
          Rekomendasi
        </span>
      </div>

      {/* Channel Bars */}
      <div className="space-y-2.5">
        <span className="text-xs font-bold text-slate-300 block">Kepadatan Kanal 2.4 GHz & 5 GHz</span>
        <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
          {channels.map((c) => {
            const isBest = c.channel === bestChannel;
            let barColor = 'bg-emerald-500';
            if (c.utilization > 70) barColor = 'bg-rose-500';
            else if (c.utilization > 40) barColor = 'bg-amber-500';

            return (
              <div key={c.channel} className="p-3 rounded-2xl bg-slate-950/60 border border-slate-800 space-y-1.5">
                <div className="flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-white font-mono">Channel {c.channel}</span>
                    {isBest && (
                      <span className="text-[9px] font-bold text-emerald-400 bg-emerald-500/10 px-1.5 py-0.2 rounded border border-emerald-500/20">
                        Terbaik
                      </span>
                    )}
                  </div>
                  <span className="text-[10px] text-slate-400 font-mono">
                    {c.aps} Router Terdeteksi ({c.utilization}%)
                  </span>
                </div>
                <div className="w-full h-2 rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${barColor}`}
                    style={{ width: `${c.utilization}%` }}
                  />
                </div>
              </div>
            );
          })}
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
