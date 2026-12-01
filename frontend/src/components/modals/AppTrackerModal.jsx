// frontend/src/components/modals/AppTrackerModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Activity, Globe, RefreshCw, Route, BarChart2 } from 'lucide-react';
import { routerApi } from '../../api/routerApi';
import { advancedApi } from '../../api/advancedApi';

export function AppTrackerModal() {
  const { activeModal, setActiveModal, routerData, showToast, confirmAction } = useApp();
  const [filterMac, setFilterMac] = useState('');
  const [logs, setLogs] = useState([]);
  const [topApps, setTopApps] = useState([]);
  const [isLoading, setIsLoading] = useState(false);

  const devices = routerData?.devices || [];

  const fetchLogs = async (mac = filterMac) => {
    setIsLoading(true);
    try {
      const data = await routerApi.getAppActivity(mac);
      if (mac) {
        setLogs(Array.isArray(data?.recent_logs) ? data.recent_logs : []);
        setTopApps(Array.isArray(data?.app_breakdown) ? data.app_breakdown : []);
      } else {
        setTopApps(Array.isArray(data?.top_apps) ? data.top_apps : []);
        const rawLogs = data?.recent_logs || data?.logs || [];
        setLogs(Array.isArray(rawLogs) ? rawLogs : []);
      }
    } catch (e) {
      console.warn('Failed to load app activity:', e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (activeModal === 'tracker') {
      fetchLogs(filterMac);
    }
  }, [activeModal, filterMac]);

  const handleAutoRouteDns = async () => {
    const ok = await confirmAction({
      title: 'Arahkan DNS Modem ke Raspberry Pi?',
      message: 'Modem Huawei HG8145V5 akan mengarahkan DHCP Primary DNS ke Raspberry Pi (192.168.100.184) agar pemantauan aplikasi & AdBlock bekerja 100% pada semua perangkat.',
      confirmText: 'Aktifkan Auto-Route DNS',
      variant: 'info'
    });
    if (!ok) return;

    try {
      showToast('Mengatur DHCP Primary DNS modem Huawei...', 'info');
      const res = await advancedApi.setDhcpAutoDns();
      showToast(res?.message || 'Auto-Route DNS berhasil diaktifkan!', 'success');
    } catch (e) {
      showToast(`Gagal: ${e.message}`, 'rose');
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'tracker'}
      onClose={() => setActiveModal(null)}
      title="Pantau Aplikasi & DNS Riil"
      subtitle="Inspeksi Aktivitas Aplikasi (YouTube, TikTok, Sosmed) Secara Transparan"
      icon={<Activity className="w-5 h-5 text-indigo-400" />}
      maxWidth="max-w-xl"
    >
      {/* Filter & Auto-Route Controls */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
        <select
          value={filterMac}
          onChange={(e) => setFilterMac(e.target.value)}
          className="flex-1 bg-slate-950/80 border border-slate-800 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-sky-500"
        >
          <option value="">Semua Perangkat (Ringkasan Global)</option>
          {devices.filter((d) => !d.is_self).map((d) => (
            <option key={d.mac} value={d.mac}>
              {d.custom_name || d.name || d.hostname || d.mac} ({d.ip})
            </option>
          ))}
        </select>

        <div className="flex items-center gap-1.5">
          <button
            onClick={handleAutoRouteDns}
            className="px-3 py-2 rounded-xl bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/30 text-emerald-300 text-xs font-bold flex items-center gap-1.5 transition"
            title="Arahkan DNS DHCP modem ke Raspberry Pi untuk tracking 100%"
          >
            <Route className="w-3.5 h-3.5" /> Auto-DNS
          </button>
          <button
            onClick={() => fetchLogs(filterMac)}
            disabled={isLoading}
            className="px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-sky-400 text-xs font-bold flex items-center gap-1 transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {/* Top Apps Breakdown */}
      {topApps.length > 0 && (
        <div className="p-3.5 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-2">
          <span className="text-[11px] font-bold text-slate-300 flex items-center gap-1.5">
            <BarChart2 className="w-3.5 h-3.5 text-indigo-400" /> Aplikasi Terpopuler
          </span>
          <div className="flex flex-wrap gap-1.5">
            {topApps.slice(0, 8).map((app, idx) => (
              <span
                key={idx}
                className="px-2.5 py-1 rounded-xl bg-indigo-500/10 border border-indigo-500/25 text-[11px] font-semibold text-indigo-300"
              >
                {app.name || app.app || 'App'} {app.count || app.hits ? `(${app.count || app.hits})` : ''}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Recent DNS Logs */}
      <div className="space-y-2">
        <span className="text-xs font-bold text-slate-300">Log Permintaan Domain & Aplikasi</span>
        <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
          {logs.length > 0 ? (
            logs.map((log, idx) => (
              <div
                key={idx}
                className="p-3 rounded-2xl bg-slate-950/80 border border-slate-800 flex items-center justify-between gap-2 text-xs"
              >
                <div className="flex items-center gap-2.5 overflow-hidden">
                  <Globe className="w-4 h-4 text-sky-400 shrink-0" />
                  <div className="overflow-hidden">
                    <span className="font-bold text-white block truncate">{log.app || log.domain || 'Web Access'}</span>
                    <span className="text-[10px] text-slate-400 font-mono block truncate">
                      {log.domain ? `${log.domain} • ` : ''}{log.client_ip || log.mac || ''}
                    </span>
                  </div>
                </div>
                <span className="text-[10px] text-slate-400 font-mono shrink-0">{log.time || '-'}</span>
              </div>
            ))
          ) : (
            <div className="text-center py-8 text-xs text-slate-500">
              {isLoading ? 'Sedang memuat data aktivitas...' : 'Belum ada log DNS terekam untuk pilihan ini.'}
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}
