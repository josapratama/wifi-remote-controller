// frontend/src/components/modals/WifiConfigModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Wifi, Save } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function WifiConfigModal() {
  const { activeModal, setActiveModal, showToast, refreshData, routerData, confirmAction } = useApp();
  const [ssid24, setSsid24] = useState('');
  const [pass24, setPass24] = useState('');
  const [ssid5, setSsid5] = useState('');
  const [pass5, setPass5] = useState('');
  const [showPass, setShowPass] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (activeModal === 'wifiConfig') {
      setSsid24(routerData?.wifi_2g?.ssid || '');
      setSsid5(routerData?.wifi_5g?.ssid || '');
      setPass24('');
      setPass5('');
    }
  }, [activeModal, routerData]);

  const handleSave = async (e) => {
    e.preventDefault();
    if (!ssid24.trim() && !ssid5.trim()) {
      showToast('Isi minimal satu nama SSID!', 'amber');
      return;
    }

    const ok = await confirmAction({
      title: 'Simpan Konfigurasi Wi-Fi Baru?',
      message: 'Perangkat yang sedang terhubung ke Wi-Fi mungkin perlu menyambung ulang jika nama SSID atau password berubah.',
      confirmText: 'Terapkan ke Modem',
      variant: 'warning'
    });
    if (!ok) return;

    setIsSaving(true);
    try {
      showToast('Menerapkan konfigurasi Wi-Fi ke modem Huawei...', 'info');
      if (ssid24 && ssid5 && ssid24 === ssid5 && pass24 === pass5) {
        await advancedApi.setWifiConfig({ band: 'BOTH', ssid: ssid24.trim(), password: pass24 });
      } else {
        const promises = [];
        if (ssid24.trim()) promises.push(advancedApi.setWifiConfig({ band: '2G', ssid: ssid24.trim(), password: pass24 }));
        if (ssid5.trim()) promises.push(advancedApi.setWifiConfig({ band: '5G', ssid: ssid5.trim(), password: pass5 }));
        await Promise.all(promises);
      }
      showToast('Konfigurasi Wi-Fi berhasil diperbarui!', 'success');
      setActiveModal(null);
      refreshData();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'wifiConfig'}
      onClose={() => setActiveModal(null)}
      title="Pengaturan SSID & Password Wi-Fi"
      subtitle="Ubah nama Wi-Fi dan password WPA2 untuk pita 2.4 GHz & 5 GHz (kosongkan password jika tidak diubah)"
      icon={<Wifi className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-lg"
    >
      <form onSubmit={handleSave} className="space-y-4">
        {/* 2.4 GHz Section */}
        <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-sky-400 flex items-center gap-1.5">
              <Wifi className="w-3.5 h-3.5" /> Wi-Fi 2.4 GHz (Jarak Jauh)
            </span>
            <span className="text-[10px] text-slate-500 font-mono">Ch {routerData?.wifi_2g?.channel || 'Auto'}</span>
          </div>

          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
              Nama SSID 2.4 GHz
            </label>
            <input
              type="text"
              value={ssid24}
              onChange={(e) => setSsid24(e.target.value)}
              placeholder="Nama SSID 2.4 GHz"
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-sky-500 font-mono"
            />
          </div>

          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
              Password Baru 2.4 GHz (Opsional, min 8 karakter)
            </label>
            <input
              type={showPass ? 'text' : 'password'}
              value={pass24}
              onChange={(e) => setPass24(e.target.value)}
              placeholder="Kosongkan jika tetap pakai password lama"
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-sky-500 font-mono"
            />
          </div>
        </div>

        {/* 5 GHz Section */}
        <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-indigo-400 flex items-center gap-1.5">
              <Wifi className="w-3.5 h-3.5" /> Wi-Fi 5 GHz (Kecepatan Tinggi)
            </span>
            <span className="text-[10px] text-indigo-400 font-mono">Ch {routerData?.wifi_5g?.channel || 'Auto'}</span>
          </div>

          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
              Nama SSID 5 GHz
            </label>
            <input
              type="text"
              value={ssid5}
              onChange={(e) => setSsid5(e.target.value)}
              placeholder="Nama SSID 5 GHz"
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>

          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
              Password Baru 5 GHz (Opsional, min 8 karakter)
            </label>
            <input
              type={showPass ? 'text' : 'password'}
              value={pass5}
              onChange={(e) => setPass5(e.target.value)}
              placeholder="Kosongkan jika tetap pakai password lama"
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>
        </div>

        <label className="flex items-center gap-2 p-3 rounded-2xl bg-slate-950/50 border border-slate-800 text-xs text-slate-300 cursor-pointer">
          <input
            type="checkbox"
            checked={showPass}
            onChange={(e) => setShowPass(e.target.checked)}
            className="rounded accent-sky-500"
          />
          <span>Tampilkan Password yang Diketik</span>
        </label>

        <button
          type="submit"
          disabled={isSaving}
          className="w-full py-3 rounded-2xl bg-sky-600 hover:bg-sky-500 text-white font-bold text-xs sm:text-sm transition flex items-center justify-center gap-2 shadow-lg shadow-sky-600/30 active:scale-98"
        >
          <Save className="w-4 h-4" />
          <span>{isSaving ? 'Menerapkan ke Modem...' : 'Simpan Konfigurasi Wi-Fi'}</span>
        </button>
      </form>
    </Modal>
  );
}
