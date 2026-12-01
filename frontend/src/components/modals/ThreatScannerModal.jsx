// frontend/src/components/modals/ThreatScannerModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { ShieldAlert, ShieldCheck, RefreshCw, AlertTriangle, Check } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function ThreatScannerModal() {
  const { activeModal, setActiveModal, showToast } = useApp();
  const [threats, setThreats] = useState([]);
  const [isScanning, setIsScanning] = useState(false);
  const [lastScan, setLastScan] = useState('Belum pernah');

  const fetchActiveThreats = async () => {
    try {
      const res = await advancedApi.getThreatLogs();
      const list = res?.recent || res?.threats || (Array.isArray(res) ? res : []);
      setThreats(Array.isArray(list) ? list : []);
    } catch (e) {
      console.warn('Threat log fetch error:', e);
    }
  };

  useEffect(() => {
    if (activeModal === 'threats') {
      fetchActiveThreats();
    }
  }, [activeModal]);

  const handleScan = async () => {
    setIsScanning(true);
    try {
      showToast('Memindai sinyal mencurigakan (Rogue AP / Evil Twin)...', 'info');
      const res = await advancedApi.scanRogueAps();
      const detected = res?.threats || res?.aps || [];
      setLastScan(res?.scanned_at || new Date().toLocaleTimeString('id-ID'));

      if (detected.length > 0) {
        setThreats((prev) => {
          const ids = new Set(prev.map((x) => x.id));
          return [...detected.filter((d) => !ids.has(d.id)), ...prev];
        });
        showToast(res?.message || `Terdeteksi ${detected.length} sinyal mencurigakan!`, 'rose');
      } else {
        showToast(res?.message || 'Lingkungan Wi-Fi 100% Bersih & Aman!', 'success');
        fetchActiveThreats();
      }
    } catch (err) {
      showToast(`Gagal scan: ${err.message}`, 'rose');
    } finally {
      setIsScanning(false);
    }
  };

  const handleDismiss = async (id) => {
    try {
      await advancedApi.dismissThreat(id);
      setThreats((prev) => prev.filter((t) => t.id !== id));
      showToast('Peringatan ditandai selesai.', 'info');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'threats'}
      onClose={() => setActiveModal(null)}
      title="Pusat Deteksi Ancaman & Rogue AP"
      subtitle="Memindai jaringan palsu (Evil Twin), ARP spoofing, dan anomali keamanan Wi-Fi"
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
              {threats.length === 0 ? 'Spektrum Wi-Fi Terlindungi' : `${threats.length} Peringatan Keamanan Aktif`}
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
        <span className="text-xs font-bold text-slate-300">Log Ancaman & Hasil Pemindaian</span>
        {threats.length > 0 ? (
          <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
            {threats.map((t, idx) => (
              <div key={t.id || idx} className="p-3 rounded-2xl bg-rose-950/20 border border-rose-500/30 flex items-start justify-between gap-2 text-xs">
                <div className="flex items-start gap-2 overflow-hidden">
                  <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                  <div className="overflow-hidden">
                    <span className="font-bold text-white block">{t.title || t.ssid || 'Ancaman Terdeteksi'}</span>
                    {t.description && (
                      <p className="text-[10px] text-slate-300 mt-0.5 leading-snug">{t.description}</p>
                    )}
                    <span className="text-[10px] text-slate-400 font-mono block mt-1">
                      {t.mac || t.bssid || '-'} {t.time ? `• ${t.time}` : ''}
                    </span>
                  </div>
                </div>
                {t.id && (
                  <button
                    onClick={() => handleDismiss(t.id)}
                    className="p-1.5 rounded-lg bg-slate-800 hover:bg-emerald-600/30 text-slate-300 hover:text-emerald-300 shrink-0 transition"
                    title="Tandai aman / abaikan"
                  >
                    <Check className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>
        ) : (
          <div className="p-6 text-center rounded-2xl bg-slate-950/40 border border-slate-800 text-xs text-slate-400">
            Tidak ada Wi-Fi palsu (Evil Twin) atau anomali keamanan aktif di sekitar rumah Anda.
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
