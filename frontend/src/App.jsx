// frontend/src/App.jsx
import React from 'react';
import { Header } from './components/layout/Header';
import { DualIspRibbon } from './components/layout/DualIspRibbon';
import { QuickToolsNav } from './components/layout/QuickToolsNav';
import { HeroBanner } from './components/dashboard/HeroBanner';
import { NetworkStatsGrid } from './components/dashboard/NetworkStatsGrid';
import { DeviceSection } from './components/dashboard/DeviceSection';
import { StarlinkModal } from './components/modals/StarlinkModal';
import { GuestVoucherModal } from './components/modals/GuestVoucherModal';
import { DeviceDetailModal } from './components/devices/DeviceDetailModal';
import { SpeedtestModal } from './components/modals/SpeedtestModal';
import { AppTrackerModal } from './components/modals/AppTrackerModal';
import { ToastContainer } from './components/common/ToastContainer';

export function App() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans selection:bg-sky-500/30 selection:text-sky-200">
      {/* 1. Sticky Navigation Header */}
      <Header />

      {/* 2. Dual-ISP Provider Ribbon (IndiHome + Starlink) */}
      <DualIspRibbon />

      {/* 3. Quick Action Tools Navigation */}
      <QuickToolsNav />

      {/* 4. Main Body */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-8 py-6 space-y-6">
        {/* Hero Banner with Master Panic Button & 4 Primary Metrics */}
        <HeroBanner />

        {/* 5-Column Network & ISP Diagnostics Grid */}
        <NetworkStatsGrid />

        {/* Connected & Blocked Devices Management */}
        <DeviceSection />
      </main>

      {/* Footer */}
      <footer className="border-t border-slate-900 bg-slate-950/80 px-4 sm:px-8 py-6 mt-12 text-center text-xs text-slate-500">
        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-3">
          <p>© 2026 Huawei Cloud Wi-Fi & Starlink Controller • Josa Pratama</p>
          <div className="flex items-center gap-2 font-mono text-[10px]">
            <span className="px-2 py-0.5 rounded-full bg-slate-900 border border-slate-800 text-slate-400">
              React 19 + Vite
            </span>
            <span className="px-2 py-0.5 rounded-full bg-slate-900 border border-slate-800 text-slate-400">
              Tailwind CSS v4
            </span>
            <span className="px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/25">
              Dual-ISP Active
            </span>
          </div>
        </div>
      </footer>

      {/* Interactive Modals */}
      <StarlinkModal />
      <GuestVoucherModal />
      <DeviceDetailModal />
      <SpeedtestModal />
      <AppTrackerModal />

      {/* Global Toast System */}
      <ToastContainer />
    </div>
  );
}

export default App;
