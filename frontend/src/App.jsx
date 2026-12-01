// frontend/src/App.jsx
import React, { lazy, Suspense } from 'react';
import { useApp } from './context/AppContext';
import { Header } from './components/layout/Header';
import { DualIspRibbon } from './components/layout/DualIspRibbon';
import { QuickToolsNav } from './components/layout/QuickToolsNav';
import { HeroBanner } from './components/dashboard/HeroBanner';
import { NetworkStatsGrid } from './components/dashboard/NetworkStatsGrid';
import { DeviceSection } from './components/dashboard/DeviceSection';
import { ConfirmDialog } from './components/common/ConfirmDialog';
import { ToastContainer } from './components/common/ToastContainer';
import { ErrorBoundary } from './components/common/ErrorBoundary';
import { AuthGate } from './components/auth/AuthGate';
import { RotateCw, WifiOff } from 'lucide-react';

// Lazy-loaded modals for fast mobile initial load (code-splitting)
const StarlinkModal = lazy(() => import('./components/modals/StarlinkModal').then((m) => ({ default: m.StarlinkModal })));
const GuestVoucherModal = lazy(() => import('./components/modals/GuestVoucherModal').then((m) => ({ default: m.GuestVoucherModal })));
const DeviceDetailModal = lazy(() => import('./components/devices/DeviceDetailModal').then((m) => ({ default: m.DeviceDetailModal })));
const SpeedtestModal = lazy(() => import('./components/modals/SpeedtestModal').then((m) => ({ default: m.SpeedtestModal })));
const AppTrackerModal = lazy(() => import('./components/modals/AppTrackerModal').then((m) => ({ default: m.AppTrackerModal })));
const QrCodeModal = lazy(() => import('./components/modals/QrCodeModal').then((m) => ({ default: m.QrCodeModal })));
const WifiConfigModal = lazy(() => import('./components/modals/WifiConfigModal').then((m) => ({ default: m.WifiConfigModal })));
const ChannelScannerModal = lazy(() => import('./components/modals/ChannelScannerModal').then((m) => ({ default: m.ChannelScannerModal })));
const ThreatScannerModal = lazy(() => import('./components/modals/ThreatScannerModal').then((m) => ({ default: m.ThreatScannerModal })));
const ScheduleModal = lazy(() => import('./components/modals/ScheduleModal').then((m) => ({ default: m.ScheduleModal })));
const FupTrackerModal = lazy(() => import('./components/modals/FupTrackerModal').then((m) => ({ default: m.FupTrackerModal })));
const NotificationSettingsModal = lazy(() => import('./components/modals/NotificationSettingsModal').then((m) => ({ default: m.NotificationSettingsModal })));
const EcoModeModal = lazy(() => import('./components/modals/EcoModeModal').then((m) => ({ default: m.EcoModeModal })));
const RouterAdvancedModal = lazy(() => import('./components/modals/RouterAdvancedModal').then((m) => ({ default: m.RouterAdvancedModal })));
const CopilotModal = lazy(() => import('./components/modals/CopilotModal').then((m) => ({ default: m.CopilotModal })));
const TopologyModal = lazy(() => import('./components/modals/TopologyModal').then((m) => ({ default: m.TopologyModal })));
const DnsFilterModal = lazy(() => import('./components/modals/DnsFilterModal').then((m) => ({ default: m.DnsFilterModal })));
const ActivityLogsModal = lazy(() => import('./components/modals/ActivityLogsModal').then((m) => ({ default: m.ActivityLogsModal })));
const SystemBackupModal = lazy(() => import('./components/modals/SystemBackupModal').then((m) => ({ default: m.SystemBackupModal })));
const IncidentQuarantineModal = lazy(() => import('./components/modals/IncidentQuarantineModal').then((m) => ({ default: m.IncidentQuarantineModal })));
const AllToolsModal = lazy(() => import('./components/modals/AllToolsModal').then((m) => ({ default: m.AllToolsModal })));
const StepUpModal = lazy(() => import('./components/modals/StepUpModal').then((m) => ({ default: m.StepUpModal })));

function ActiveModalRenderer({ activeModal, onCloseModal }) {
  if (!activeModal) return null;
  return (
    <ErrorBoundary compact onReset={onCloseModal}>
      <Suspense fallback={null}>
        {activeModal === 'starlink' && <StarlinkModal />}
        {activeModal === 'voucher' && <GuestVoucherModal />}
        {activeModal === 'deviceDetail' && <DeviceDetailModal />}
        {activeModal === 'speedtest' && <SpeedtestModal />}
        {activeModal === 'tracker' && <AppTrackerModal />}
        {activeModal === 'qrTamu' && <QrCodeModal />}
        {activeModal === 'wifiConfig' && <WifiConfigModal />}
        {activeModal === 'channelScanner' && <ChannelScannerModal />}
        {activeModal === 'threats' && <ThreatScannerModal />}
        {activeModal === 'schedules' && <ScheduleModal />}
        {activeModal === 'fup' && <FupTrackerModal />}
        {activeModal === 'notifications' && <NotificationSettingsModal />}
        {activeModal === 'eco' && <EcoModeModal />}
        {activeModal === 'routerAdvanced' && <RouterAdvancedModal />}
        {activeModal === 'copilot' && <CopilotModal />}
        {activeModal === 'topology' && <TopologyModal />}
        {activeModal === 'dnsFilter' && <DnsFilterModal />}
        {activeModal === 'logs' && <ActivityLogsModal />}
        {activeModal === 'systemBackup' && <SystemBackupModal />}
        {activeModal === 'incidents' && <IncidentQuarantineModal />}
        {activeModal === 'allTools' && <AllToolsModal />}
        {activeModal === 'stepUp' && <StepUpModal />}
      </Suspense>
    </ErrorBoundary>
  );
}

export function App() {
  const { isAuthenticated, isCheckingAuth, isWsConnected, activeModal, setActiveModal, refreshData } = useApp();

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
      <ErrorBoundary>
        <AuthGate />
        <ToastContainer />
      </ErrorBoundary>
    );
  }

  // 3. Authenticated: Render Full Dashboard
  return (
    <ErrorBoundary>
      <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans selection:bg-sky-500/30 selection:text-sky-200">
        {/* 1. Sticky Navigation Header with All Tools Hub */}
        <Header />

        {/* WebSocket Disconnected Fallback Banner */}
        {!isWsConnected && (
          <div className="bg-amber-950/60 border-b border-amber-500/30 px-4 sm:px-8 py-2 text-xs text-amber-200">
            <div className="max-w-7xl mx-auto flex items-center justify-between gap-3">
              <span className="flex items-center gap-2 font-medium">
                <WifiOff className="w-3.5 h-3.5 text-amber-400 shrink-0" />
                <span>Koneksi live WebSocket terputus — menggunakan sinkronisasi HTTP otomatis tiap 6 detik.</span>
              </span>
              <button
                type="button"
                onClick={() => refreshData(false)}
                className="px-2.5 py-1 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 font-bold text-[11px] shrink-0 transition"
              >
                Segarkan
              </button>
            </div>
          </div>
        )}

        {/* 2. Dual-ISP Provider Ribbon (IndiHome + Starlink) */}
        <DualIspRibbon />

        {/* 3. Quick Action Tools Navigation */}
        <QuickToolsNav />

        {/* 4. Main Body */}
        <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-8 py-6 space-y-6">
          <HeroBanner />
          <NetworkStatsGrid />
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

        {/* Code-Split Lazy Modals */}
        <ActiveModalRenderer activeModal={activeModal} onCloseModal={() => setActiveModal(null)} />

        {/* Global Confirmation Dialog & Toast System */}
        <ConfirmDialog />
        <ToastContainer />
      </div>
    </ErrorBoundary>
  );
}

export default App;
