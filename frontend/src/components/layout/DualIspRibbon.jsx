// frontend/src/components/layout/DualIspRibbon.jsx
import React from 'react';
import { useApp } from '../../context/AppContext';
import { Network, Satellite, Shuffle } from 'lucide-react';
import { ISP_MODES } from '../../utils/constants';

export function DualIspRibbon() {
  const { routerData, changeIspMode, setActiveModal } = useApp();
  const currentMode = routerData?.isp_mode || ISP_MODES.INDIHOME;
  const starlink = routerData?.starlink;
  const starlinkConnected = starlink?.connected || starlink?.online || false;

  return (
    <div className="bg-slate-900/60 border-b border-slate-800/80 px-4 sm:px-8 py-2.5">
      <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3">
        {/* Left: 3-way ISP Switcher */}
        <div className="flex items-center gap-1.5 p-1 rounded-2xl bg-slate-950/80 border border-slate-800 text-xs font-semibold">
          <button
            onClick={() => changeIspMode(ISP_MODES.INDIHOME)}
            className={`px-3 py-1.5 rounded-xl transition flex items-center gap-1.5 ${
              currentMode === ISP_MODES.INDIHOME
                ? 'bg-sky-600 text-white shadow-md shadow-sky-600/30'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            <Network className="w-3.5 h-3.5" />
            <span>IndiHome Fiber</span>
          </button>

          <button
            onClick={() => changeIspMode(ISP_MODES.STARLINK)}
            className={`px-3 py-1.5 rounded-xl transition flex items-center gap-1.5 ${
              currentMode === ISP_MODES.STARLINK
                ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/30'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            <Satellite className="w-3.5 h-3.5" />
            <span>Starlink LEO</span>
          </button>

          <button
            onClick={() => changeIspMode(ISP_MODES.HYBRID)}
            className={`px-3 py-1.5 rounded-xl transition flex items-center gap-1.5 ${
              currentMode === ISP_MODES.HYBRID
                ? 'bg-amber-600 text-white shadow-md shadow-amber-600/30'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            <Shuffle className="w-3.5 h-3.5" />
            <span>Auto-Failover</span>
          </button>
        </div>

        {/* Right: Starlink Satellite Quick Status Pill */}
        <button
          onClick={() => setActiveModal('starlink')}
          className="flex items-center gap-2 px-3 py-1.5 rounded-2xl bg-slate-950/60 hover:bg-slate-900 border border-slate-800/80 text-xs transition group"
        >
          <div className="flex items-center gap-1.5">
            <Satellite className="w-3.5 h-3.5 text-indigo-400 group-hover:scale-110 transition-transform" />
            <span className="font-semibold text-slate-300">Satelit Starlink</span>
          </div>
          <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider border ${
            starlinkConnected
              ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
              : 'bg-indigo-500/10 text-indigo-400 border-indigo-500/30'
          }`}>
            {starlinkConnected ? 'Tersambung' : 'Standby / Siap'}
          </span>
        </button>
      </div>
    </div>
  );
}
