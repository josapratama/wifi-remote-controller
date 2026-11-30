// frontend/src/components/modals/AppTrackerModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Activity, Globe, Shield, RefreshCw } from 'lucide-react';
import { routerApi } from '../../api/routerApi';

export function AppTrackerModal() {
  const { activeModal, setActiveModal, selectedDevice } = useApp();
  const [logs, setLogs] = useState([]);
  const [isLoading, setIsLoading] = useState(false);

  const fetchLogs = async () => {
    setIsLoading(true);
    try {
      const data = await routerApi.getAppActivity(selectedDevice?.mac || '');
      const rawList = data?.recent_logs || data?.logs || data?.top_apps || (Array.isArray(data) ? data : []);
      setLogs(Array.isArray(rawList) ? rawList : []);
    } catch (e) {
      console.warn('Failed to load app activity:', e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (activeModal === 'tracker') {
      fetchLogs();
    }
  }, [activeModal]);

  return (
    <Modal
      isOpen={activeModal === 'tracker'}
      onClose={() => setActiveModal(null)}
      title="Pantau Aplikasi & DNS Riil"
      subtitle="Inspeksi Aktivitas Aplikasi (YouTube, TikTok, Sosmed) Secara Transparan"
      icon={<Activity className="w-5 h-5 text-indigo-400" />}
      maxWidth="max-w-xl"
    >
      <div className="flex items-center justify-between">
        <span className="text-xs font-bold text-slate-300">Aktivitas DNS Terakhir</span>
        <button
          onClick={fetchLogs}
          disabled={isLoading}
          className="text-xs text-sky-400 hover:text-sky-300 flex items-center gap-1 font-semibold"
        >
          <RefreshCw className={`w-3 h-3 ${isLoading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
        {logs.length > 0 ? (
          logs.map((log, idx) => (
            <div
              key={idx}
              className="p-3 rounded-2xl bg-slate-950/80 border border-slate-800 flex items-center justify-between text-xs"
            >
              <div className="flex items-center gap-2.5 overflow-hidden">
                <Globe className="w-4 h-4 text-sky-400 shrink-0" />
                <div className="overflow-hidden">
                  <span className="font-bold text-white block truncate">{log.domain || log.app || 'Web Access'}</span>
                  <span className="text-[10px] text-slate-500 font-mono">{log.client_ip || log.mac || '-'}</span>
                </div>
              </div>
              <span className="text-[10px] text-slate-400 font-mono shrink-0">{log.time || 'Barusan'}</span>
            </div>
          ))
        ) : (
          <div className="text-center py-8 text-xs text-slate-500">
            {isLoading ? 'Sedang memuat data aktivitas...' : 'Belum ada log DNS terekam.'}
          </div>
        )}
      </div>
    </Modal>
  );
}
