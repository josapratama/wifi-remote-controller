// frontend/src/components/layout/QuickToolsNav.jsx
import React from 'react';
import { useApp } from '../../context/AppContext';
import {
  Gauge, Activity, Radio, ShieldAlert, Database, Clock, Leaf,
  QrCode, LayoutGrid, Bot, Share2, ShieldCheck, ScrollText
} from 'lucide-react';

export function QuickToolsNav() {
  const { setActiveModal } = useApp();

  const tools = [
    { id: 'copilot', label: 'AI Copilot', icon: <Bot className="w-3.5 h-3.5 text-sky-400" /> },
    { id: 'topology', label: 'Topologi', icon: <Share2 className="w-3.5 h-3.5 text-indigo-400" /> },
    { id: 'dnsFilter', label: 'AdBlock & DNS', icon: <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" /> },
    { id: 'speedtest', label: 'Speedtest', icon: <Gauge className="w-3.5 h-3.5 text-amber-400" /> },
    { id: 'tracker', label: 'Pantau Aplikasi', icon: <Activity className="w-3.5 h-3.5 text-indigo-400" /> },
    { id: 'channelScanner', label: 'Analisis Kanal', icon: <Radio className="w-3.5 h-3.5 text-sky-400" /> },
    { id: 'threats', label: 'Ancaman', icon: <ShieldAlert className="w-3.5 h-3.5 text-rose-400" /> },
    { id: 'incidents', label: 'Karantina & Failover', icon: <ShieldCheck className="w-3.5 h-3.5 text-amber-400" /> },
    { id: 'fup', label: 'Kuota FUP', icon: <Database className="w-3.5 h-3.5 text-amber-400" /> },
    { id: 'schedules', label: 'Jam Tidur', icon: <Clock className="w-3.5 h-3.5 text-indigo-400" /> },
    { id: 'eco', label: 'Eco & LED', icon: <Leaf className="w-3.5 h-3.5 text-emerald-400" /> },
    { id: 'qrTamu', label: 'QR Wi-Fi', icon: <QrCode className="w-3.5 h-3.5 text-teal-400" /> },
    { id: 'logs', label: 'Log & Laporan', icon: <ScrollText className="w-3.5 h-3.5 text-sky-300" /> },
    { id: 'allTools', label: 'Semua Alat...', icon: <LayoutGrid className="w-3.5 h-3.5 text-white" /> }
  ];

  return (
    <div className="overflow-x-auto py-2.5 px-4 sm:px-8 bg-slate-950/40 border-b border-slate-900 scrollbar-none">
      <div className="max-w-7xl mx-auto flex items-center gap-2">
        {tools.map((t) => (
          <button
            key={t.id}
            onClick={() => setActiveModal(t.id)}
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
