// frontend/src/components/modals/ScheduleModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Clock, Plus, Trash2, Moon, Leaf } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function ScheduleModal() {
  const { activeModal, setActiveModal, showToast, routerData } = useApp();
  const [schedules, setSchedules] = useState([]);
  const [name, setName] = useState('Jam Tidur Anak');
  const [targetMac, setTargetMac] = useState('');
  const [startTime, setStartTime] = useState('22:00');
  const [endTime, setEndTime] = useState('05:30');
  const [isBusy, setIsBusy] = useState(false);

  const devices = routerData?.devices || [];

  const fetchSchedules = async () => {
    try {
      const data = await advancedApi.getSchedules();
      if (Array.isArray(data)) setSchedules(data);
    } catch (e) {
      console.warn('Failed to load schedules:', e);
    }
  };

  useEffect(() => {
    if (activeModal === 'schedules') {
      fetchSchedules();
    }
  }, [activeModal]);

  const handleAddSchedule = async (e) => {
    e.preventDefault();
    if (!targetMac) {
      showToast('Pilih perangkat target terlebih dahulu!', 'amber');
      return;
    }
    setIsBusy(true);
    try {
      showToast('Menambahkan jadwal tidur perangkat...', 'info');
      await advancedApi.addSchedule({
        name: name.trim() || 'Jam Tidur',
        target_mac: targetMac,
        start_time: startTime,
        end_time: endTime
      });
      showToast('Jadwal pemblokiran otomatis berhasil disimpan!', 'success');
      setTargetMac('');
      fetchSchedules();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await advancedApi.deleteSchedule(id);
      showToast('Jadwal dihapus.', 'info');
      fetchSchedules();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleToggle = async (id, current) => {
    try {
      await advancedApi.toggleSchedule(id, !current);
      fetchSchedules();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const findDeviceName = (mac) => {
    const dev = devices.find((d) => String(d.mac || '').toUpperCase() === String(mac || '').toUpperCase());
    return dev ? (dev.custom_name || dev.name || dev.hostname || mac) : mac;
  };

  return (
    <Modal
      isOpen={activeModal === 'schedules'}
      onClose={() => setActiveModal(null)}
      title="Jadwal Jam Tidur (Parental Schedule)"
      subtitle="Blokir akses internet perangkat tertentu secara otomatis selama rentang jam tidur"
      icon={<Clock className="w-5 h-5 text-indigo-400" />}
      maxWidth="max-w-lg"
    >
      {/* Quick jump to Eco Night Mode for Global Wi-Fi */}
      <div className="p-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-between gap-2 text-xs">
        <span className="text-slate-300">Ingin mematikan <b>seluruh Wi-Fi rumah</b> saat malam?</span>
        <button
          type="button"
          onClick={() => setActiveModal('eco')}
          className="px-2.5 py-1 rounded-xl bg-emerald-600/20 hover:bg-emerald-600/30 text-emerald-300 font-bold border border-emerald-500/30 flex items-center gap-1 shrink-0"
        >
          <Leaf className="w-3 h-3" /> Eco Mode
        </button>
      </div>

      {/* Form: Add Bedtime Schedule */}
      <form onSubmit={handleAddSchedule} className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
        <span className="text-xs font-bold text-white flex items-center gap-1.5">
          <Plus className="w-3.5 h-3.5 text-indigo-400" /> Tambah Jadwal Blokir Perangkat
        </span>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
              Label Jadwal
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Contoh: Jam Tidur Anak"
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
            />
          </div>

          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
              Perangkat Target
            </label>
            <select
              value={targetMac}
              onChange={(e) => setTargetMac(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl px-2.5 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
            >
              <option value="">-- Pilih Perangkat --</option>
              {devices.filter((d) => !d.is_self).map((d) => (
                <option key={d.mac} value={d.mac}>
                  {d.custom_name || d.name || d.hostname || d.mac}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
              Mulai Blokir (WIB)
            </label>
            <input
              type="time"
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2 text-xs text-white focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>

          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
              Buka Kembali (WIB)
            </label>
            <input
              type="time"
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2 text-xs text-white focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>
        </div>

        <button
          type="submit"
          disabled={isBusy}
          className="w-full py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-xs transition flex items-center justify-center gap-1.5 shadow-md shadow-indigo-600/20 active:scale-98"
        >
          <Clock className="w-3.5 h-3.5" />
          <span>{isBusy ? 'Menyimpan...' : 'Simpan Jadwal Otomatis'}</span>
        </button>
      </form>

      {/* Schedule List */}
      <div className="space-y-2">
        <span className="text-xs font-bold text-slate-300">Daftar Jadwal Aktif ({schedules.length})</span>
        <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
          {schedules.length > 0 ? (
            schedules.map((s) => (
              <div
                key={s.id}
                className="p-3 rounded-2xl bg-slate-950/60 border border-slate-800 flex items-center justify-between gap-2 text-xs"
              >
                <div className="flex items-center gap-3 overflow-hidden">
                  <div className="p-2 rounded-xl shrink-0 bg-indigo-500/10 text-indigo-400">
                    <Moon className="w-4 h-4" />
                  </div>
                  <div className="overflow-hidden">
                    <span className="font-bold text-white block truncate">
                      {s.name || 'Jam Tidur'} • {s.start_time} - {s.end_time} WIB
                    </span>
                    <span className="text-[10px] text-slate-400 font-mono block truncate">
                      {findDeviceName(s.target_mac)} ({s.target_mac})
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    onClick={() => handleToggle(s.id, s.enabled)}
                    className={`px-2 py-1 rounded-lg text-[10px] font-bold border ${
                      s.enabled
                        ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                        : 'bg-slate-800 text-slate-400 border-slate-700'
                    }`}
                  >
                    {s.enabled ? 'Aktif' : 'Nonaktif'}
                  </button>
                  <button
                    onClick={() => handleDelete(s.id)}
                    className="p-1.5 text-rose-400 hover:text-rose-300 rounded-lg hover:bg-rose-500/10 transition"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))
          ) : (
            <div className="text-center py-6 text-xs text-slate-500">
              Belum ada jadwal tidur perangkat dibuat.
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}
