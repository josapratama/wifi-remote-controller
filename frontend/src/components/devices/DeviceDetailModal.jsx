// frontend/src/components/devices/DeviceDetailModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Settings, Shield, ShieldAlert, Zap, Gauge, Edit3, Tag } from 'lucide-react';
import { routerApi } from '../../api/routerApi';
import { formatMac } from '../../utils/formatters';

export function DeviceDetailModal() {
  const { activeModal, setActiveModal, selectedDevice, showToast, refreshData, toggleBlockDevice } = useApp();
  const [customName, setCustomName] = useState('');
  const [group, setGroup] = useState('umum');
  const [isVip, setIsVip] = useState(false);
  const [speedLimit, setSpeedLimit] = useState(0); // 0 = unlimited
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (selectedDevice) {
      setCustomName(selectedDevice.name || selectedDevice.hostname || '');
      setGroup(selectedDevice.group || 'umum');
      setIsVip(selectedDevice.is_vip || false);
      setSpeedLimit(selectedDevice.speed_limit_kbps || 0);
    }
  }, [selectedDevice]);

  if (!selectedDevice) return null;

  const isBlocked = selectedDevice.is_blocked || false;
  const mac = formatMac(selectedDevice.mac);

  const handleSaveMetadata = async () => {
    setIsSaving(true);
    try {
      showToast('Menyimpan pengaturan perangkat...', 'info');
      await routerApi.updateDeviceMeta(selectedDevice.mac, {
        name: customName,
        group,
        is_vip: isVip,
        speed_limit_kbps: speedLimit
      });
      showToast('Pengaturan perangkat berhasil disimpan!', 'success');
      setActiveModal(null);
      refreshData();
    } catch (e) {
      showToast(`Gagal: ${e.message}`, 'rose');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'deviceDetail'}
      onClose={() => setActiveModal(null)}
      title="Kelola Detail Perangkat"
      subtitle={`${selectedDevice.name || selectedDevice.hostname || 'Device'} (${mac})`}
      icon={<Settings className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-lg"
    >
      {/* Device Info Header */}
      <div className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800 grid grid-cols-2 gap-2 text-xs font-mono">
        <div>
          <span className="text-[9px] text-slate-500 uppercase block">IP Address</span>
          <span className="font-bold text-white">{selectedDevice.ip || '-'}</span>
        </div>
        <div>
          <span className="text-[9px] text-slate-500 uppercase block">MAC Address</span>
          <span className="font-bold text-white truncate block">{mac}</span>
        </div>
      </div>

      {/* Form: Custom Name */}
      <div className="space-y-1">
        <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
          <Edit3 className="w-3.5 h-3.5 text-sky-400" />
          <span>Nama Alias Perangkat</span>
        </label>
        <input
          type="text"
          value={customName}
          onChange={(e) => setCustomName(e.target.value)}
          placeholder="Contoh: Laptop Kerja Josa"
          className="w-full bg-slate-950/80 border border-slate-800 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-sky-500"
        />
      </div>

      {/* Form: Group Selector */}
      <div className="space-y-1">
        <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
          <Tag className="w-3.5 h-3.5 text-indigo-400" />
          <span>Kategori / Grup</span>
        </label>
        <div className="grid grid-cols-4 gap-2">
          {['keluarga', 'iot', 'tamu', 'umum'].map((grp) => (
            <button
              key={grp}
              type="button"
              onClick={() => setGroup(grp)}
              className={`py-2 rounded-xl text-xs font-semibold uppercase tracking-wider transition ${
                group === grp
                  ? 'bg-sky-600 text-white shadow-md shadow-sky-600/30'
                  : 'bg-slate-950/60 text-slate-400 hover:text-white border border-slate-800'
              }`}
            >
              {grp}
            </button>
          ))}
        </div>
      </div>

      {/* Form: Speed Limiter */}
      <div className="space-y-1">
        <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider flex items-center gap-1.5">
          <Gauge className="w-3.5 h-3.5 text-amber-400" />
          <span>Batas Kecepatan Bandwidth</span>
        </label>
        <div className="grid grid-cols-4 gap-2">
          {[
            { val: 0, label: 'Bebas' },
            { val: 2048, label: '2 Mbps' },
            { val: 5120, label: '5 Mbps' },
            { val: 10240, label: '10 Mbps' }
          ].map((spd) => (
            <button
              key={spd.val}
              type="button"
              onClick={() => setSpeedLimit(spd.val)}
              className={`py-2 rounded-xl text-xs font-semibold transition ${
                speedLimit === spd.val
                  ? 'bg-amber-600 text-white shadow-md shadow-amber-600/30'
                  : 'bg-slate-950/60 text-slate-400 hover:text-white border border-slate-800'
              }`}
            >
              {spd.label}
            </button>
          ))}
        </div>
      </div>

      {/* VIP Priority Toggle */}
      <div className="p-3.5 rounded-2xl bg-amber-500/10 border border-amber-500/20 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <Zap className="w-4 h-4 text-amber-400" />
          <div>
            <span className="text-xs font-bold text-white block">Prioritas VIP Bandwidth</span>
            <span className="text-[10px] text-slate-400">Jaminan latency rendah & bypass QoS</span>
          </div>
        </div>
        <input
          type="checkbox"
          checked={isVip}
          onChange={(e) => setIsVip(e.target.checked)}
          className="w-4 h-4 accent-amber-500 rounded"
        />
      </div>

      {/* Action Footer */}
      <div className="flex items-center justify-between gap-3 pt-3 border-t border-slate-800/80">
        <button
          type="button"
          onClick={() => {
            toggleBlockDevice(selectedDevice.mac, isBlocked);
            setActiveModal(null);
          }}
          className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-1.5 ${
            isBlocked
              ? 'bg-emerald-600 hover:bg-emerald-500 text-white'
              : 'bg-rose-600/80 hover:bg-rose-600 text-white'
          }`}
        >
          {isBlocked ? <Shield className="w-3.5 h-3.5" /> : <ShieldAlert className="w-3.5 h-3.5" />}
          <span>{isBlocked ? 'Buka Blokir' : 'Blokir Perangkat'}</span>
        </button>

        <button
          type="button"
          onClick={handleSaveMetadata}
          disabled={isSaving}
          className="px-5 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-bold transition shadow-md shadow-sky-600/20"
        >
          Simpan Perubahan
        </button>
      </div>
    </Modal>
  );
}
