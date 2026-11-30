// frontend/src/components/layout/QuickToolsNav.jsx
import React from 'react';
import { useApp } from '../../context/AppContext';
import { Gauge, Activity, Network, ShieldAlert, Star, Leaf, QrCode, Ticket, Satellite, Power } from 'lucide-react';
import { routerApi } from '../../api/routerApi';

export function QuickToolsNav() {
  const { setActiveModal, showToast, refreshData } = useApp();

  const handleReboot = async () => {
    if (!window.confirm('Reboot modem Huawei HG8145V5 sekarang? Koneksi akan terputus ~2 menit.')) return;
    try {
      showToast('Mengirim sinyal reboot ke modem...', 'warning');
      await routerApi.rebootRouter();
      showToast('Modem sedang reboot. Silakan tunggu.', 'info');
      refreshData();
    } catch (e) {
      showToast(`Gagal reboot: ${e.message}`, 'rose');
    }
  };

  const tools = [
    { id: 'speedtest', label: 'Speedtest', icon: <Gauge className="w-3.5 h-3.5 text-amber-400" />, action: () => setActiveModal('speedtest') },
    { id: 'tracker', label: 'Pantau Aplikasi', icon: <Activity className="w-3.5 h-3.5 text-indigo-400" />, action: () => setActiveModal('tracker') },
    { id: 'starlink', label: 'Satelit LEO', icon: <Satellite className="w-3.5 h-3.5 text-sky-400" />, action: () => setActiveModal('starlink') },
    { id: 'voucher', label: 'Voucher Tamu', icon: <Ticket className="w-3.5 h-3.5 text-emerald-400" />, action: () => setActiveModal('voucher') },
    { id: 'reboot', label: 'Reboot Modem', icon: <Power className="w-3.5 h-3.5 text-rose-400" />, action: handleReboot }
  ];

  return (
    <div className="overflow-x-auto py-2.5 px-4 sm:px-8 bg-slate-950/40 border-b border-slate-900 scrollbar-none">
      <div className="max-w-7xl mx-auto flex items-center gap-2">
        {tools.map((t) => (
          <button
            key={t.id}
            onClick={t.action}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900/80 hover:bg-slate-800 border border-slate-800/80 hover:border-slate-700 text-xs font-semibold text-slate-300 hover:text-white transition whitespace-nowrap shrink-0 shadow-sm"
          >
            {t.icon}
            <span>{t.label}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
