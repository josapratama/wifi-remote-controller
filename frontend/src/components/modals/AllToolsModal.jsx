// frontend/src/components/modals/AllToolsModal.jsx
import React from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import {
  LayoutGrid, Gauge, Wifi, Radio, QrCode, Satellite, Ticket,
  ShieldAlert, Activity, Clock, Database, Leaf, Settings2,
  Bell, Power, Bot, Share2, ShieldCheck, ScrollText, HardDriveDownload
} from 'lucide-react';
import { routerApi } from '../../api/routerApi';

export function AllToolsModal() {
  const { activeModal, setActiveModal, showToast, refreshData, confirmAction } = useApp();

  const handleReboot = async () => {
    const ok = await confirmAction({
      title: 'Reboot Modem Huawei HG8145V5?',
      message: 'Seluruh koneksi internet rumah akan terputus sekitar 2 menit saat modem memulai ulang.',
      confirmText: 'Ya, Reboot Modem',
      variant: 'danger'
    });
    if (!ok) return;
    try {
      showToast('Mengirim sinyal reboot ke modem...', 'warning');
      await routerApi.rebootRouter();
      showToast('Modem sedang reboot. Silakan tunggu ±2 menit.', 'info');
      setActiveModal(null);
      refreshData();
    } catch (e) {
      showToast(`Gagal reboot: ${e.message}`, 'rose');
    }
  };

  const categories = [
    {
      title: 'Kecerdasan & Visualisasi',
      tools: [
        { id: 'copilot', label: 'AI Network Copilot', desc: 'Tanya diagnosa & kontrol via chat', icon: <Bot className="w-5 h-5 text-sky-400" /> },
        { id: 'topology', label: 'Peta Topologi', desc: 'Visualisasi jalur & heatmap sinyal', icon: <Share2 className="w-5 h-5 text-indigo-400" /> },
        { id: 'logs', label: 'Log & Laporan', desc: 'Audit sistem, grafik & export PDF/CSV', icon: <ScrollText className="w-5 h-5 text-emerald-400" /> }
      ]
    },
    {
      title: 'Wi-Fi, Sinyal & Dual-ISP',
      tools: [
        { id: 'speedtest', label: 'Uji Speedtest', desc: 'Uji bandwidth & grafik tren Ookla', icon: <Gauge className="w-5 h-5 text-amber-400" /> },
        { id: 'wifiConfig', label: 'SSID & Password', desc: 'Ubah nama & kunci Wi-Fi 2.4G/5G', icon: <Wifi className="w-5 h-5 text-sky-400" /> },
        { id: 'channelScanner', label: 'Analisis Kanal', desc: 'Pindai kepadatan spektrum sekitar', icon: <Radio className="w-5 h-5 text-indigo-400" /> },
        { id: 'qrTamu', label: 'QR Sambung Wi-Fi', desc: 'Scan HP & cetak kartu tamu', icon: <QrCode className="w-5 h-5 text-emerald-400" /> },
        { id: 'starlink', label: 'Satelit Starlink', desc: 'Telemetri & kontrol parabola LEO', icon: <Satellite className="w-5 h-5 text-indigo-400" /> }
      ]
    },
    {
      title: 'Keamanan, AdBlock & Akses Tamu',
      tools: [
        { id: 'dnsFilter', label: 'AdBlock & Local DNS', desc: 'Blokir iklan, judi & domain .home', icon: <ShieldCheck className="w-5 h-5 text-emerald-400" /> },
        { id: 'voucher', label: 'Voucher Tamu', desc: 'Tiket durasi akses internet tamu', icon: <Ticket className="w-5 h-5 text-amber-400" /> },
        { id: 'threats', label: 'Deteksi Ancaman', desc: 'Pindai Rogue AP & Evil Twin', icon: <ShieldAlert className="w-5 h-5 text-rose-400" /> },
        { id: 'incidents', label: 'Karantina & Failover', desc: 'Auto-karantina, failover & insiden', icon: <ShieldCheck className="w-5 h-5 text-amber-400" /> },
        { id: 'tracker', label: 'Pantau Aplikasi', desc: 'Inspeksi traffic, DNS & Auto-Route', icon: <Activity className="w-5 h-5 text-sky-400" /> }
      ]
    },
    {
      title: 'Otomasi & Efisiensi',
      tools: [
        { id: 'schedules', label: 'Jadwal Jam Tidur', desc: 'Blokir otomatis per perangkat', icon: <Clock className="w-5 h-5 text-indigo-400" /> },
        { id: 'fup', label: 'Kuota FUP', desc: 'Monitoring pemakaian bulanan', icon: <Database className="w-5 h-5 text-amber-400" /> },
        { id: 'eco', label: 'Eco Mode & LED', desc: 'Wi-Fi auto-sleep & lampu modem', icon: <Leaf className="w-5 h-5 text-emerald-400" /> }
      ]
    },
    {
      title: 'Sistem & Router Lanjutan',
      tools: [
        { id: 'routerAdvanced', label: 'WAN, Port, DMZ & ONT', desc: 'Diagnostik WAN, static IP & LOID', icon: <Settings2 className="w-5 h-5 text-indigo-400" /> },
        { id: 'notifications', label: 'Notifikasi & Push', desc: 'Telegram, Discord, Speaker & PWA', icon: <Bell className="w-5 h-5 text-sky-400" /> },
        { id: 'systemBackup', label: 'Backup & Sesi Login', desc: 'Cadangkan JSON & kelola sesi admin', icon: <HardDriveDownload className="w-5 h-5 text-emerald-400" /> },
        { id: 'reboot', label: 'Reboot Modem', desc: 'Mulai ulang perangkat router', icon: <Power className="w-5 h-5 text-rose-400" />, action: handleReboot }
      ]
    }
  ];

  return (
    <Modal
      isOpen={activeModal === 'allTools'}
      onClose={() => setActiveModal(null)}
      title="Pusat Alat & Pengaturan Lengkap"
      subtitle="Seluruh suite enterprise Huawei HG8145V5 & Starlink LEO Hub"
      icon={<LayoutGrid className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-3xl"
    >
      <div className="space-y-5">
        {categories.map((cat, idx) => (
          <div key={idx} className="space-y-2">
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
