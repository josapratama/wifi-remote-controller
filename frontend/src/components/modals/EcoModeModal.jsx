// frontend/src/components/modals/EcoModeModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Leaf, Lightbulb, Moon, Save } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function EcoModeModal() {
  const { activeModal, setActiveModal, showToast, refreshData } = useApp();
  const [ledEnabled, setLedEnabled] = useState(true);
  const [ecoEnabled, setEcoEnabled] = useState(false);
  const [startTime, setStartTime] = useState('01:00');
  const [endTime, setEndTime] = useState('05:00');
  const [band, setBand] = useState('both');
  const [isBusy, setIsBusy] = useState(false);

  useEffect(() => {
    if (activeModal === 'eco') {
      advancedApi.getLedStatus().then((d) => {
        if (d) {
          const val = d.enabled !== undefined ? d.enabled : d.led_enabled;
          if (val !== undefined) setLedEnabled(Boolean(val));
        }
      }).catch(() => {});

      advancedApi.getEcoMode().then((d) => {
        if (d) {
          setEcoEnabled(Boolean(d.enabled));
          if (d.start_time) setStartTime(d.start_time);
          if (d.end_time) setEndTime(d.end_time);
          if (d.band) setBand(d.band);
        }
      }).catch(() => {});
    }
  }, [activeModal]);

  const handleToggleLed = async () => {
    const next = !ledEnabled;
    setIsBusy(true);
    try {
      showToast(`${next ? 'Menyalakan' : 'Mematikan'} lampu LED modem...`, 'info');
      await advancedApi.setLedStatus(next);
      setLedEnabled(next);
      showToast(`Lampu LED modem berhasil ${next ? 'dinyalakan' : 'dimatikan'}!`, 'success');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  const handleSaveEco = async (e) => {
    e.preventDefault();
    setIsBusy(true);
    try {
      showToast('Menyimpan jadwal Eco Night Mode...', 'info');
      await advancedApi.saveEcoMode({
        enabled: ecoEnabled,
        start_time: startTime,
        end_time: endTime,
        band
      });
      showToast('Jadwal Eco Night Mode berhasil disimpan!', 'success');
      refreshData();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'eco'}
      onClose={() => setActiveModal(null)}
      title="Eco Night Mode & Kontrol Lampu LED"
      subtitle="Penghematan daya Wi-Fi malam hari dan kenyamanan tanpa silau lampu indikator"
      icon={<Leaf className="w-5 h-5 text-emerald-400" />}
      maxWidth="max-w-lg"
    >
      {/* 1. LED Control Card */}
      <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className={`p-2.5 rounded-2xl ${ledEnabled ? 'bg-amber-500/10 text-amber-400' : 'bg-slate-800 text-slate-500'}`}>
              <Lightbulb className="w-5 h-5" />
            </div>
            <div>
              <span className="text-xs font-bold text-white block">Lampu Indikator Fisik Modem</span>
              <span className="text-[10px] text-slate-400">
                {ledEnabled ? 'Menyala normal' : 'Dimatikan (Mode Tenang)'}
              </span>
            </div>
          </div>

          <button
            onClick={handleToggleLed}
            disabled={isBusy}
            className={`px-4 py-2 rounded-xl text-xs font-bold transition shrink-0 ${
              ledEnabled
                ? 'bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 border border-amber-500/30'
                : 'bg-emerald-600 hover:bg-emerald-500 text-white shadow-md'
            }`}
          >
            {ledEnabled ? 'Matikan LED' : 'Nyalakan LED'}
          </button>
        </div>

        <p className="text-[11px] text-slate-400 leading-relaxed border-t border-slate-800/80 pt-2.5">
          Mematikan lampu LED modem Huawei tidak memutus internet — ideal jika modem berada di kamar tidur.
        </p>
      </div>

      {/* 2. Eco Night Mode Global Wi-Fi Auto-Sleep */}
      <form onSubmit={handleSaveEco} className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3.5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Moon className="w-4 h-4 text-emerald-400" />
            <span className="text-xs font-bold text-white">Jadwal Eco Night Mode (Matikan Wi-Fi Otomatis)</span>
          </div>
          <label className="inline-flex items-center gap-2 cursor-pointer text-xs">
            <input
              type="checkbox"
              checked={ecoEnabled}
              onChange={(e) => setEcoEnabled(e.target.checked)}
              className="w-4 h-4 accent-emerald-500 rounded"
            />
            <span className={ecoEnabled ? 'text-emerald-400 font-bold' : 'text-slate-400'}>
              {ecoEnabled ? 'Aktif' : 'Nonaktif'}
            </span>
          </label>
        </div>

        <div className="grid grid-cols-3 gap-2.5">
          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase block mb-1">Mati Jam</label>
            <input
              type="time"
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2 text-xs text-white font-mono"
            />
          </div>
          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase block mb-1">Nyala Jam</label>
            <input
              type="time"
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2 text-xs text-white font-mono"
            />
          </div>
          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase block mb-1">Pita Wi-Fi</label>
            <select
              value={band}
              onChange={(e) => setBand(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2 text-xs text-white"
            >
              <option value="both">Semua (2.4G & 5G)</option>
              <option value="2g">Hanya 2.4 GHz</option>
              <option value="5g">Hanya 5 GHz</option>
            </select>
          </div>
        </div>

        <button
          type="submit"
          disabled={isBusy}
          className="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs transition flex items-center justify-center gap-1.5 shadow-md shadow-emerald-600/20"
        >
          <Save className="w-3.5 h-3.5" />
          <span>Simpan Jadwal Eco Mode</span>
        </button>
      </form>
    </Modal>
  );
}
