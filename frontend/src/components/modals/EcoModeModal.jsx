// frontend/src/components/modals/EcoModeModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Leaf, Lightbulb, Moon, Sun, Power } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function EcoModeModal() {
  const { activeModal, setActiveModal, showToast } = useApp();
  const [ledEnabled, setLedEnabled] = useState(true);
  const [isBusy, setIsBusy] = useState(false);

  useEffect(() => {
    if (activeModal === 'eco') {
      advancedApi.getLedStatus().then((d) => {
        if (d && d.led_enabled !== undefined) setLedEnabled(d.led_enabled);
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

  return (
    <Modal
      isOpen={activeModal === 'eco'}
      onClose={() => setActiveModal(null)}
      title="Eco Mode & Kontrol Lampu LED"
      subtitle="Penghematan daya dan kenyamanan malam hari tanpa silau lampu indikator"
      icon={<Leaf className="w-5 h-5 text-emerald-400" />}
      maxWidth="max-w-md"
    >
      {/* LED Control Card */}
      <div className="p-5 rounded-3xl bg-slate-950/80 border border-slate-800 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className={`p-2.5 rounded-2xl ${ledEnabled ? 'bg-amber-500/10 text-amber-400' : 'bg-slate-800 text-slate-500'}`}>
              <Lightbulb className="w-5 h-5" />
            </div>
            <div>
              <span className="text-xs font-bold text-white block">Lampu Indikator Modem</span>
              <span className="text-[10px] text-slate-400">
                {ledEnabled ? 'Menyala normal' : 'Dimatikan (Mode Malam)'}
              </span>
            </div>
          </div>

          <button
            onClick={handleToggleLed}
            disabled={isBusy}
            className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-1.5 ${
              ledEnabled
                ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                : 'bg-emerald-600 text-white shadow-md'
            }`}
          >
            {ledEnabled ? 'Matikan LED' : 'Nyalakan LED'}
          </button>
        </div>

        <p className="text-[11px] text-slate-400 leading-relaxed border-t border-slate-800/80 pt-3">
          Mematikan lampu LED modem Huawei tidak mempengaruhi koneksi internet sama sekali, ideal saat modem diletakkan di dalam kamar tidur agar tidak silau di malam hari.
        </p>
      </div>
    </Modal>
  );
}
