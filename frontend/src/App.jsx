// frontend/src/App.jsx
import React from 'react';
import { useApp } from './context/AppContext';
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
import { QrCodeModal } from './components/modals/QrCodeModal';
import { WifiConfigModal } from './components/modals/WifiConfigModal';
import { ChannelScannerModal } from './components/modals/ChannelScannerModal';
import { ThreatScannerModal } from './components/modals/ThreatScannerModal';
import { ScheduleModal } from './components/modals/ScheduleModal';
import { FupTrackerModal } from './components/modals/FupTrackerModal';
import { NotificationSettingsModal } from './components/modals/NotificationSettingsModal';
import { EcoModeModal } from './components/modals/EcoModeModal';
import { RouterAdvancedModal } from './components/modals/RouterAdvancedModal';
import { AllToolsModal } from './components/modals/AllToolsModal';
import { StepUpModal } from './components/modals/StepUpModal';
import { CopilotModal } from './components/modals/CopilotModal';
import { TopologyModal } from './components/modals/TopologyModal';
import { DnsFilterModal } from './components/modals/DnsFilterModal';
import { ActivityLogsModal } from './components/modals/ActivityLogsModal';
import { SystemBackupModal } from './components/modals/SystemBackupModal';
import { ConfirmDialog } from './components/common/ConfirmDialog';
import { ToastContainer } from './components/common/ToastContainer';
import { AuthGate } from './components/auth/AuthGate';
import { RotateCw } from 'lucide-react';

export function App() {
  const { isAuthenticated, isCheckingAuth } = useApp();

  // 1. Loading screen while verifying SSO session
  if (isCheckingAuth) {
    return (
      <div className="min-h-screen bg-slate-950 flex flex-col items-center justify-center gap-3">
        <RotateCw className="w-8 h-8 text-sky-500 animate-spin" />
        <span className="text-xs font-mono text-slate-400 tracking-wider uppercase">
          Memeriksa Sesi Keamanan Cloud...
        </span>
      </div>
    );
  }

  // 2. Unauthenticated: Render AuthGate (SSO Login / Password / Voucher)
  if (!isAuthenticated) {
    return (
      <>
        <AuthGate />
        <ToastContainer />
      </>
    );
  }

  // 3. Authenticated: Render Full Dashboard
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans selection:bg-sky-500/30 selection:text-sky-200">
      {/* 1. Sticky Navigation Header with All Tools Hub */}
      <Header />

      {/* 2. Dual-ISP Provider Ribbon (IndiHome + Starlink) */}
      <DualIspRibbon />

      {/* 3. Quick Action Tools Navigation */}
      <QuickToolsNav />

      {/* 4. Main Body */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-8 py-6 space-y-6">
        {/* Hero Banner with Master Panic Button, VIP Mode & Interactive 2.4G/5G Toggles */}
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

      {/* Interactive Modals - Core */}
      <StarlinkModal />
      <GuestVoucherModal />
      <DeviceDetailModal />
      <SpeedtestModal />
      <AppTrackerModal />

      {/* Interactive Modals - Advanced & Intelligence Suite */}
      <QrCodeModal />
      <WifiConfigModal />
      <ChannelScannerModal />
      <ThreatScannerModal />
      <ScheduleModal />
      <FupTrackerModal />
      <NotificationSettingsModal />
      <EcoModeModal />
      <RouterAdvancedModal />
      <CopilotModal />
      <TopologyModal />
      <DnsFilterModal />
      <ActivityLogsModal />
      <SystemBackupModal />
      <AllToolsModal />
      <StepUpModal />

      {/* Global Confirmation Dialog & Toast System */}
      <ConfirmDialog />
      <ToastContainer />
    </div>
  );
}

export default App;
