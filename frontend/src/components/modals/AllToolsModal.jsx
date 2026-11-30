// frontend/src/components/modals/AllToolsModal.jsx
import React from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import {
  LayoutGrid, Gauge, Wifi, Radio, QrCode, Satellite, Ticket,
  ShieldAlert, Activity, Clock, Database, Leaf, Settings2,
  Bell, Power, Shield
} from 'lucide-react';
import { routerApi } from '../../api/routerApi';

export function AllToolsModal() {
  const { activeModal, setActiveModal, showToast, refreshData } = useApp();

  const handleReboot = async () => {
    if (!window.confirm('Reboot modem Huawei HG8145V5 sekarang? Koneksi akan terputus ~2 menit.')) return;
    try {
      showToast('Mengirim sinyal reboot ke modem...', 'warning');
      await routerApi.rebootRouter();
      showToast('Modem sedang reboot. Silakan tunggu.', 'info');
      setActiveModal(null);
      refreshData();
    } catch (e) {
      showToast(`Gagal reboot: ${e.message}`, 'rose');
    }
  };

  const categories = [
    {
      title: 'Wi-Fi & Sinyal',
      tools: [
        { id: 'speedtest', label: 'Uji Speedtest', desc: 'Uji bandwidth riil Ookla', icon: <Gauge className="w-5 h-5 text-amber-400" /> },
        { id: 'wifiConfig', label: 'SSID & Password', desc: 'Ubah nama & kunci Wi-Fi', icon: <Wifi className="w-5 h-5 text-sky-400" /> },
        { id: 'channelScanner', label: 'Analisis Kanal', desc: 'Pindai kepadatan frekuensi', icon: <Radio className="w-5 h-5 text-indigo-400" /> },
        { id: 'qrTamu', label: 'QR Sambung Wi-Fi', desc: 'Scan kamera tanpa password', icon: <QrCode className="w-5 h-5 text-emerald-400" /> },
        { id: 'starlink', label: 'Satelit Starlink', desc: 'Telemetri & kontrol antena', icon: <Satellite className="w-5 h-5 text-indigo-400" /> }
      ]
    },
    {
      title: 'Keamanan & Akses Tamu',
      tools: [
        { id: 'voucher', label: 'Voucher Tamu', desc: 'Tiket durasi akses internet', icon: <Ticket className="w-5 h-5 text-amber-400" /> },
        { id: 'threats', label: 'Deteksi Ancaman', desc: 'Pindai Rogue AP & kloning', icon: <ShieldAlert className="w-5 h-5 text-rose-400" /> },
        { id: 'tracker', label: 'Pantau Aplikasi', desc: 'Inspeksi traffic & domain DNS', icon: <Activity className="w-5 h-5 text-sky-400" /> }
      ]
    },
    {
      title: 'Otomasi & Efisiensi',
      tools: [
        { id: 'schedules', label: 'Jadwal Otomatis', desc: 'Mati/nyala otomatis jam tidur', icon: <Clock className="w-5 h-5 text-indigo-400" /> },
        { id: 'fup', label: 'Kuota FUP', desc: 'Estimasi pemakaian bulanan', icon: <Database className="w-5 h-5 text-amber-400" /> },
        { id: 'eco', label: 'Eco & Lampu LED', desc: 'Matikan LED modem malam hari', icon: <Leaf className="w-5 h-5 text-emerald-400" /> }
      ]
    },
    {
      title: 'Sistem & Router Lanjutan',
      tools: [
        { id: 'routerAdvanced', label: 'Port, DMZ & ONT', desc: 'Port forward, static IP & LOID', icon: <Settings2 className="w-5 h-5 text-indigo-400" /> },
        { id: 'notifications', label: 'Telegram & Discord', desc: 'Bot alert & webhooks', icon: <Bell className="w-5 h-5 text-sky-400" /> },
        { id: 'reboot', label: 'Reboot Modem', desc: 'Mulai ulang perangkat router', icon: <Power className="w-5 h-5 text-rose-400" />, action: handleReboot }
      ]
    }
  ];

  return (
    <Modal
      isOpen={activeModal === 'allTools'}
      onClose={() => setActiveModal(null)}
      title="Pusat Alat & Pengaturan Lengkap"
      subtitle="Semua 28 fitur pengelolaan Huawei HG8145V5 & Starlink LEO Hub"
      icon={<LayoutGrid className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-3xl"
    >
      <div className="space-y-6">
        {categories.map((cat, idx) => (
          <div key={idx} className="space-y-2.5">
            <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider block">
              {cat.title}
            </span>
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2.5">
              {cat.tools.map((t) => (
                <button
                  key={t.id}
                  onClick={() => {
                    if (t.action) t.action();
                    else setActiveModal(t.id);
                  }}
                  className="p-3.5 rounded-2xl bg-slate-950/60 hover:bg-slate-900 border border-slate-800/80 hover:border-slate-700 transition text-left flex items-start gap-3 group shadow-sm active:scale-98"
                >
                  <div className="p-2 rounded-xl bg-slate-900 border border-slate-800 group-hover:scale-110 transition-transform shrink-0">
                    {t.icon}
                  </div>
                  <div>
                    <h4 className="text-xs font-bold text-white group-hover:text-sky-300 transition-colors">
                      {t.label}
                    </h4>
                    <p className="text-[10px] text-slate-400 mt-0.5 leading-tight">
                      {t.desc}
                    </p>
                  </div>
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
    </Modal>
  );
}
