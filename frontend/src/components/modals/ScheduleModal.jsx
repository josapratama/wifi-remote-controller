// frontend/src/components/modals/ScheduleModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Clock, Plus, Trash2, Power, Calendar } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function ScheduleModal() {
  const { activeModal, setActiveModal, showToast } = useApp();
  const [schedules, setSchedules] = useState([]);
  const [action, setAction] = useState('off'); // 'on' | 'off'
  const [time, setTime] = useState('23:00');
  const [days, setDays] = useState(['Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab', 'Min']);
  const [isBusy, setIsBusy] = useState(false);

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
    setIsBusy(true);
    try {
      showToast('Menambahkan jadwal Wi-Fi otomatis...', 'info');
      await advancedApi.addSchedule({
        action,
        time,
        days,
        enabled: true
      });
      showToast('Jadwal berhasil ditambahkan!', 'success');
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

  return (
    <Modal
      isOpen={activeModal === 'schedules'}
      onClose={() => setActiveModal(null)}
      title="Jadwal Wi-Fi Otomatis"
      subtitle="Atur waktu mati dan nyala Wi-Fi secara terjadwal (misal: mati saat jam tidur)"
      icon={<Clock className="w-5 h-5 text-indigo-400" />}
      maxWidth="max-w-lg"
    >
      {/* Form: Add Schedule */}
      <form onSubmit={handleAddSchedule} className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
        <span className="text-xs font-bold text-white flex items-center gap-1.5">
          <Plus className="w-3.5 h-3.5 text-indigo-400" /> Tambah Aturan Jadwal
        </span>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
              Aksi Wi-Fi
            </label>
            <select
              value={action}
              onChange={(e) => setAction(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2.5 text-xs text-white focus:outline-none focus:border-indigo-500 font-semibold"
            >
              <option value="off">Matikan Wi-Fi</option>
              <option value="on">Nyalakan Wi-Fi</option>
            </select>
          </div>

          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
              Waktu (WIB)
            </label>
            <input
              type="time"
              value={time}
              onChange={(e) => setTime(e.target.value)}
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
          <span>Simpan Jadwal Otomatis</span>
        </button>
      </form>

      {/* Schedule List */}
      <div className="space-y-2">
        <span className="text-xs font-bold text-slate-300">Daftar Jadwal Aktif</span>
        <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
          {schedules.length > 0 ? (
            schedules.map((s) => (
              <div
                key={s.id || s.schedule_id}
                className="p-3 rounded-2xl bg-slate-950/60 border border-slate-800 flex items-center justify-between text-xs"
              >
                <div className="flex items-center gap-3">
                  <div className={`p-2 rounded-xl shrink-0 ${
                    s.action === 'off' ? 'bg-rose-500/10 text-rose-400' : 'bg-emerald-500/10 text-emerald-400'
                  }`}>
                    <Power className="w-4 h-4" />
                  </div>
                  <div>
                    <span className="font-bold text-white block">
                      {s.action === 'off' ? 'Matikan Wi-Fi' : 'Nyalakan Wi-Fi'} • {s.time} WIB
                    </span>
                    <span className="text-[10px] text-slate-400">Setiap Hari</span>
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handleToggle(s.id || s.schedule_id, s.enabled)}
                    className={`px-2 py-1 rounded-lg text-[10px] font-bold border ${
                      s.enabled
                        ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                        : 'bg-slate-800 text-slate-400 border-slate-700'
                    }`}
                  >
                    {s.enabled ? 'Aktif' : 'Mati'}
                  </button>
                  <button
                    onClick={() => handleDelete(s.id || s.schedule_id)}
                    className="p-1.5 text-rose-400 hover:text-rose-300 rounded-lg hover:bg-rose-500/10 transition"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))
          ) : (
            <div className="text-center py-6 text-xs text-slate-500">
              Belum ada jadwal otomatis dibuat.
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}
