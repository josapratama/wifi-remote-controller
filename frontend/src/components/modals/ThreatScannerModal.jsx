// frontend/src/components/modals/ThreatScannerModal.jsx
import React, { useState } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { ShieldAlert, ShieldCheck, RefreshCw, AlertTriangle, Radio } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function ThreatScannerModal() {
  const { activeModal, setActiveModal, showToast } = useApp();
  const [threats, setThreats] = useState([]);
  const [isScanning, setIsScanning] = useState(false);
  const [lastScan, setLastScan] = useState('Belum pernah');

  const handleScan = async () => {
    setIsScanning(true);
    try {
      showToast('Memindai sinyal mencurigakan di sekitar rumah...', 'info');
      const res = await advancedApi.scanRogueAps();
      const detected = res?.aps || [];
      setThreats(detected);
      setLastScan(new Date().toLocaleTimeString('id-ID'));
      if (detected.length === 0) {
        showToast('Lingkungan Wi-Fi 100% Bersih & Aman!', 'success');
      } else {
        showToast(`Terdeteksi ${detected.length} sinyal mencurigakan!`, 'rose');
      }
    } catch (err) {
      showToast(`Gagal scan: ${err.message}`, 'rose');
    } finally {
      setIsScanning(false);
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'threats'}
      onClose={() => setActiveModal(null)}
      title="Deteksi Ancaman Wi-Fi & Rogue AP"
      subtitle="Memindai jaringan palsu (Evil Twin), deauth attack, atau AP kloningan di sekitar rumah"
      icon={<ShieldAlert className="w-5 h-5 text-rose-400" />}
      maxWidth="max-w-lg"
    >
      {/* Security Status Banner */}
      <div className={`p-4 rounded-2xl border flex items-center justify-between ${
        threats.length === 0
          ? 'bg-emerald-500/10 border-emerald-500/25'
          : 'bg-rose-500/10 border-rose-500/25'
      }`}>
        <div className="flex items-center gap-3">
          <div className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 ${
            threats.length === 0 ? 'bg-emerald-500/20 text-emerald-400' : 'bg-rose-500/20 text-rose-400'
          }`}>
            {threats.length === 0 ? <ShieldCheck className="w-5 h-5" /> : <ShieldAlert className="w-5 h-5" />}
          </div>
          <div>
            <span className="text-xs font-bold text-white block">
              {threats.length === 0 ? 'Spektrum Wi-Fi Terlindungi' : `${threats.length} Ancaman Terdeteksi!`}
            </span>
            <span className="text-[10px] text-slate-400">
              Pindai terakhir: {lastScan}
            </span>
          </div>
        </div>
        <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold border ${
          threats.length === 0
            ? 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30'
            : 'bg-rose-500/20 text-rose-400 border-rose-500/30'
        }`}>
          {threats.length === 0 ? 'AMAN' : 'WASPADA'}
        </span>
      </div>

      {/* Threats List */}
      <div className="space-y-2">
        <span className="text-xs font-bold text-slate-300">Hasil Pemindaian Sinyal</span>
        {threats.length > 0 ? (
          <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
            {threats.map((t, idx) => (
              <div key={idx} className="p-3 rounded-2xl bg-rose-950/20 border border-rose-500/30 flex items-center justify-between text-xs">
                <div className="flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
                  <div>
                    <span className="font-bold text-white block">{t.ssid || 'SSID Kembar'}</span>
                    <span className="text-[10px] text-slate-400 font-mono">{t.bssid || t.mac} • Ch {t.channel}</span>
                  </div>
                </div>
                <span className="text-[10px] font-bold text-rose-400 bg-rose-500/10 px-2 py-0.5 rounded-full border border-rose-500/20">
                  {t.type || 'Rogue AP'}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <div className="p-6 text-center rounded-2xl bg-slate-950/40 border border-slate-800 text-xs text-slate-400">
            Tidak ada Wi-Fi palsu atau serangan deauth terdeteksi di sekitar frekuensi Anda.
          </div>
        )}
      </div>

      <button
        onClick={handleScan}
        disabled={isScanning}
        className="w-full py-3 rounded-2xl bg-gradient-to-r from-rose-600 to-rose-500 hover:from-rose-500 hover:to-rose-400 text-white font-bold text-xs sm:text-sm transition flex items-center justify-center gap-2 shadow-lg shadow-rose-600/30 active:scale-98"
      >
        <RefreshCw className={`w-4 h-4 ${isScanning ? 'animate-spin' : ''}`} />
        <span>{isScanning ? 'Sedang Memindai Frekuensi...' : 'Pindai Ancaman & Rogue AP'}</span>
      </button>
    </Modal>
  );
}
