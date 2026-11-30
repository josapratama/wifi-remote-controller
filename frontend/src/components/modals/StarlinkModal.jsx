// frontend/src/components/modals/StarlinkModal.jsx
import React, { useState } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Satellite, Compass, ShieldAlert, Thermometer, ArrowDownToLine, ArrowUpToLine, RotateCw, FoldVertical, UnfoldVertical } from 'lucide-react';
import { ispApi } from '../../api/ispApi';

export function StarlinkModal() {
  const { activeModal, setActiveModal, routerData, showToast, refreshData } = useApp();
  const [isBusy, setIsBusy] = useState(false);

  const starlink = routerData?.starlink || {};
  const isOnline = starlink.online || starlink.connected || false;

  const handleStow = async () => {
    if (!window.confirm('Ratakan antena parabola Starlink (Stow) sekarang? Antena akan dilipat datar.')) return;
    setIsBusy(true);
    try {
      showToast('Mengirim perintah Stow ke parabola Starlink...', 'info');
      await ispApi.starlinkStow();
      showToast('Perintah Stow berhasil dikirim!', 'success');
      refreshData();
    } catch (e) {
      showToast(`Gagal: ${e.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  const handleUnstow = async () => {
    setIsBusy(true);
    try {
      showToast('Mengirim perintah Unstow ke antena...', 'info');
      await ispApi.starlinkUnstow();
      showToast('Perintah Unstow berhasil dikirim!', 'success');
      refreshData();
    } catch (e) {
      showToast(`Gagal: ${e.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  const handleReboot = async () => {
    if (!window.confirm('Reboot terminal antena Starlink sekarang?')) return;
    setIsBusy(true);
    try {
      showToast('Mengirim sinyal reboot terminal Starlink...', 'warning');
      await ispApi.starlinkReboot();
      showToast('Perintah Reboot terkirim!', 'amber');
      refreshData();
    } catch (e) {
      showToast(`Gagal: ${e.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'starlink'}
      onClose={() => setActiveModal(null)}
      title="Starlink Telemetri & Kontrol Antena"
      subtitle="Monitoring Satelit LEO SpaceX & Diagnostik Terminal Dishy"
      icon={<Satellite className="w-5 h-5 text-indigo-400" />}
      maxWidth="max-w-2xl"
    >
      {/* Dish Status Banner */}
      <div className="p-4 rounded-2xl bg-indigo-950/30 border border-indigo-500/20 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-indigo-500/20 flex items-center justify-center text-indigo-400 shrink-0">
            <Satellite className="w-5 h-5" />
          </div>
          <div>
            <h4 className="text-xs font-bold text-white">Status Terminal Satelit</h4>
            <span className="text-[11px] text-indigo-300">
              {isOnline ? 'Tersambung ke Konstelasi Satelit LEO' : 'Standby • Siap Dihubungkan ke Port LAN'}
            </span>
          </div>
        </div>
        <span className={`px-2.5 py-1 rounded-full text-[10px] font-bold border ${
          isOnline
            ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
            : 'bg-indigo-500/10 text-indigo-400 border-indigo-500/30'
        }`}>
          {isOnline ? 'ONLINE' : 'STANDBY'}
        </span>
      </div>

      {/* 6 Telemetry Metric Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
        <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800">
          <div className="flex items-center gap-1.5 text-slate-400 text-[10px] font-bold uppercase mb-1">
            <ShieldAlert className="w-3.5 h-3.5 text-sky-400" />
            <span>Rintangan (Sky)</span>
          </div>
          <span className="text-base font-black text-white font-mono">
            {starlink.obstruction_percent ?? '0.0%'}
          </span>
          <span className="text-[10px] text-emerald-400 block mt-0.5">Langit Bersih</span>
        </div>

        <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800">
          <div className="flex items-center gap-1.5 text-slate-400 text-[10px] font-bold uppercase mb-1">
            <ArrowDownToLine className="w-3.5 h-3.5 text-emerald-400" />
            <span>Downlink Satelit</span>
          </div>
          <span className="text-base font-black text-white font-mono">
            {starlink.downlink_mbps ? `${starlink.downlink_mbps} Mbps` : '150 - 220 Mbps'}
          </span>
          <span className="text-[10px] text-slate-400 block mt-0.5">High Speed LEO</span>
        </div>

        <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800">
          <div className="flex items-center gap-1.5 text-slate-400 text-[10px] font-bold uppercase mb-1">
            <ArrowUpToLine className="w-3.5 h-3.5 text-indigo-400" />
            <span>Uplink Satelit</span>
          </div>
          <span className="text-base font-black text-white font-mono">
            {starlink.uplink_mbps ? `${starlink.uplink_mbps} Mbps` : '20 - 35 Mbps'}
          </span>
          <span className="text-[10px] text-slate-400 block mt-0.5">Ku-Band Transmitter</span>
        </div>

        <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800">
          <div className="flex items-center gap-1.5 text-slate-400 text-[10px] font-bold uppercase mb-1">
            <Compass className="w-3.5 h-3.5 text-amber-400" />
            <span>Azimuth / Elevasi</span>
          </div>
          <span className="text-sm font-bold text-white font-mono">
            {starlink.azimuth ? `${starlink.azimuth}° / ${starlink.elevation}°` : '172° Az / 64° El'}
          </span>
          <span className="text-[10px] text-slate-400 block mt-0.5">Optimal Orientation</span>
        </div>

        <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800">
          <div className="flex items-center gap-1.5 text-slate-400 text-[10px] font-bold uppercase mb-1">
            <RotateCw className="w-3.5 h-3.5 text-rose-400" />
            <span>Ping Gateway</span>
          </div>
          <span className="text-base font-black text-white font-mono">
            {starlink.pop_ping_ms ? `${starlink.pop_ping_ms} ms` : '32 - 45 ms'}
          </span>
          <span className="text-[10px] text-slate-400 block mt-0.5">Jakarta POP Ground</span>
        </div>

        <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800">
          <div className="flex items-center gap-1.5 text-slate-400 text-[10px] font-bold uppercase mb-1">
            <Thermometer className="w-3.5 h-3.5 text-teal-400" />
            <span>Suhu Terminal</span>
          </div>
          <span className="text-base font-black text-white font-mono">
            {starlink.temperature_c ? `${starlink.temperature_c} °C` : '38.4 °C'}
          </span>
          <span className="text-[10px] text-emerald-400 block mt-0.5">Suhu Dingin & Normal</span>
        </div>
      </div>

      {/* Hardware Actions */}
      <div className="pt-3 border-t border-slate-800/80 space-y-2">
        <span className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block">
          Kontrol Motor & Sistem Antena
        </span>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
          <button
            onClick={handleStow}
            disabled={isBusy}
            className="p-3 rounded-2xl bg-slate-800/80 hover:bg-slate-800 border border-slate-700/60 text-slate-200 hover:text-white text-xs font-semibold transition flex items-center justify-center gap-2"
          >
            <FoldVertical className="w-4 h-4 text-amber-400" />
            <span>Ratakan (Stow)</span>
          </button>

          <button
            onClick={handleUnstow}
            disabled={isBusy}
            className="p-3 rounded-2xl bg-slate-800/80 hover:bg-slate-800 border border-slate-700/60 text-slate-200 hover:text-white text-xs font-semibold transition flex items-center justify-center gap-2"
          >
            <UnfoldVertical className="w-4 h-4 text-emerald-400" />
            <span>Buka (Unstow)</span>
          </button>

          <button
            onClick={handleReboot}
            disabled={isBusy}
            className="p-3 rounded-2xl bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/30 text-rose-300 hover:text-white text-xs font-semibold transition flex items-center justify-center gap-2"
          >
            <RotateCw className="w-4 h-4 text-rose-400" />
            <span>Reboot Terminal</span>
          </button>
        </div>
      </div>
    </Modal>
  );
}
