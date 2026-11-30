// frontend/src/components/modals/FupTrackerModal.jsx
import React, { useState } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Database, AlertCircle, Calendar, ArrowUpRight, CheckCircle2 } from 'lucide-react';

export function FupTrackerModal() {
  const { activeModal, setActiveModal } = useApp();
  const [quotaLimitGb, setQuotaLimitGb] = useState(1200);
  const [usedGb, setUsedGb] = useState(384.2);

  const percentage = Math.min(100, Math.round((usedGb / quotaLimitGb) * 100));
  const remainingGb = Math.max(0, (quotaLimitGb - usedGb).toFixed(1));

  let statusColor = 'text-emerald-400';
  let barColor = 'bg-emerald-500';
  if (percentage > 85) {
    statusColor = 'text-rose-400';
    barColor = 'bg-rose-500';
  } else if (percentage > 60) {
    statusColor = 'text-amber-400';
    barColor = 'bg-amber-500';
  }

  return (
    <Modal
      isOpen={activeModal === 'fup'}
      onClose={() => setActiveModal(null)}
      title="Kalkulator & Kuota FUP IndiHome"
      subtitle="Monitoring batas pemakaian wajar (Fair Usage Policy) paket internet rumah Anda"
      icon={<Database className="w-5 h-5 text-amber-400" />}
      maxWidth="max-w-md"
    >
      {/* Gauge & Percentage Banner */}
      <div className="p-5 rounded-3xl bg-slate-950/80 border border-slate-800 text-center space-y-3">
        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
          Pemakaian Kuota Bulan Ini
        </span>
        <div className="flex items-baseline justify-center gap-1.5 font-mono">
          <span className="text-3xl font-black text-white">{usedGb}</span>
          <span className="text-sm text-slate-400">/ {quotaLimitGb} GB</span>
        </div>

        {/* Progress Bar */}
        <div className="w-full h-3 rounded-full bg-slate-800 overflow-hidden">
          <div
            className={`h-full rounded-full transition-all duration-500 ${barColor}`}
            style={{ width: `${percentage}%` }}
          />
        </div>

        <div className="flex items-center justify-between text-xs font-semibold text-slate-400 pt-1">
          <span>Terpakai {percentage}%</span>
          <span className={statusColor}>Sisa {remainingGb} GB</span>
        </div>
      </div>

      {/* Preset FUP Tier Selector */}
      <div className="space-y-1.5">
        <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
          Pilih Batas Paket Langganan (GB)
        </label>
        <div className="grid grid-cols-4 gap-2 font-mono text-xs font-semibold">
          {[500, 1000, 1200, 2000].map((tier) => (
            <button
              key={tier}
              onClick={() => setQuotaLimitGb(tier)}
              className={`py-2 rounded-xl border transition ${
                quotaLimitGb === tier
                  ? 'bg-amber-600 text-white border-amber-500 shadow-md shadow-amber-600/30'
                  : 'bg-slate-950/60 text-slate-400 border-slate-800 hover:text-white'
              }`}
            >
              {tier} GB
            </button>
          ))}
        </div>
      </div>

      {/* Info Card */}
      <div className="p-3.5 rounded-2xl bg-sky-500/10 border border-sky-500/20 text-xs text-slate-300 space-y-1">
        <span className="font-bold text-sky-400 flex items-center gap-1.5">
          <CheckCircle2 className="w-3.5 h-3.5" /> Kecepatan Internet 100% Penuh
        </span>
        <p className="text-[11px] text-slate-400 leading-relaxed">
          Kuota belum melebihi ambang batas FUP 1. Kecepatan download dan upload tetap maksimal tanpa penurunan batas.
        </p>
      </div>
    </Modal>
  );
}
