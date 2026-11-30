// frontend/src/components/modals/GuestVoucherModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Ticket, Copy, Trash2, CheckCircle2, Clock, Plus, Smartphone } from 'lucide-react';
import { voucherApi } from '../../api/voucherApi';
import { VOUCHER_DURATIONS } from '../../utils/constants';

export function GuestVoucherModal() {
  const { activeModal, setActiveModal, showToast, routerData, refreshData } = useApp();
  const [vouchers, setVouchers] = useState([]);
  const [duration, setDuration] = useState(120);
  const [count, setCount] = useState(1);
  const [redeemCode, setRedeemCode] = useState('');
  const [selectedMac, setSelectedMac] = useState('');
  const [isGenerating, setIsGenerating] = useState(false);

  const fetchVouchers = async () => {
    try {
      const data = await voucherApi.getVouchers();
      if (Array.isArray(data)) setVouchers(data);
    } catch (e) {
      console.warn('Failed to load vouchers:', e);
    }
  };

  useEffect(() => {
    if (activeModal === 'voucher') {
      fetchVouchers();
    }
  }, [activeModal]);

  const handleGenerate = async () => {
    setIsGenerating(true);
    try {
      showToast('Membuat kode voucher tamu...', 'info');
      const res = await voucherApi.generateVouchers(duration, count);
      showToast(`${count} kode voucher berhasil dibuat!`, 'success');
      fetchVouchers();
    } catch (e) {
      showToast(`Gagal: ${e.message}`, 'rose');
    } finally {
      setIsGenerating(false);
    }
  };

  const handleCopy = (code) => {
    navigator.clipboard.writeText(code);
    showToast(`Kode voucher disalin: ${code}`, 'success');
  };

  const handleDelete = async (code) => {
    try {
      await voucherApi.deleteVoucher(code);
      showToast(`Voucher ${code} dihapus.`, 'info');
      fetchVouchers();
    } catch (e) {
      showToast(`Gagal: ${e.message}`, 'rose');
    }
  };

  const handleRedeem = async () => {
    if (!redeemCode.trim()) {
      showToast('Masukkan kode voucher terlebih dahulu!', 'amber');
      return;
    }
    try {
      showToast('Mengaktifkan voucher untuk perangkat...', 'info');
      const res = await voucherApi.redeemVoucher(redeemCode.trim().toUpperCase(), selectedMac);
      showToast(res.message || 'Voucher berhasil diaktifkan!', 'success');
      setRedeemCode('');
      fetchVouchers();
      refreshData();
    } catch (e) {
      showToast(`Gagal: ${e.message}`, 'rose');
    }
  };

  const devices = routerData?.devices || [];

  return (
    <Modal
      isOpen={activeModal === 'voucher'}
      onClose={() => setActiveModal(null)}
      title="Guest Voucher Generator"
      subtitle="Buat dan kelola kode tiket akses Wi-Fi berdurasi untuk tamu"
      icon={<Ticket className="w-5 h-5 text-amber-400" />}
      maxWidth="max-w-xl"
    >
      {/* 1. Generator Form */}
      <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-slate-200 flex items-center gap-1.5">
            <Plus className="w-3.5 h-3.5 text-amber-400" /> Buat Kode Voucher Baru
          </span>
          <span className="text-[10px] text-slate-400">Generate token berdurasi</span>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="text-[10px] font-bold text-slate-400 block mb-1 uppercase tracking-wider">
              Durasi Akses
            </label>
            <select
              value={duration}
              onChange={(e) => setDuration(Number(e.target.value))}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2.5 text-xs text-white focus:outline-none focus:border-amber-500"
            >
              {VOUCHER_DURATIONS.map((d) => (
                <option key={d.value} value={d.value}>{d.label}</option>
              ))}
            </select>
          </div>

          <div>
            <label className="text-[10px] font-bold text-slate-400 block mb-1 uppercase tracking-wider">
              Jumlah Voucher
            </label>
            <select
              value={count}
              onChange={(e) => setCount(Number(e.target.value))}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2.5 text-xs text-white focus:outline-none focus:border-amber-500"
            >
              <option value="1">1 Lembar</option>
              <option value="3">3 Lembar</option>
              <option value="5">5 Lembar</option>
            </select>
          </div>
        </div>

        <button
          onClick={handleGenerate}
          disabled={isGenerating}
          className="w-full py-2.5 rounded-xl bg-amber-600 hover:bg-amber-500 text-white font-bold text-xs transition flex items-center justify-center gap-2 shadow-md shadow-amber-600/20 active:scale-98"
        >
          <Ticket className="w-4 h-4" />
          <span>Buat Kode Voucher</span>
        </button>
      </div>

      {/* 2. Direct Redemption for a Device */}
      <div className="p-4 rounded-2xl bg-emerald-950/20 border border-emerald-500/25 space-y-3">
        <span className="text-xs font-bold text-emerald-400 flex items-center gap-1.5">
          <CheckCircle2 className="w-3.5 h-3.5" /> Aktivasi Langsung ke Perangkat
        </span>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          <div>
            <label className="text-[10px] font-bold text-slate-400 block mb-1 uppercase">Perangkat</label>
            <select
              value={selectedMac}
              onChange={(e) => setSelectedMac(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2 text-xs text-white"
            >
              <option value="">-- Pilih Perangkat (Opsional) --</option>
              {devices.map((d) => (
                <option key={d.mac} value={d.mac}>
                  {d.name || d.hostname || d.mac} {d.is_blocked ? '(Diblokir)' : ''}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="text-[10px] font-bold text-slate-400 block mb-1 uppercase">Kode Voucher</label>
            <input
              type="text"
              value={redeemCode}
              onChange={(e) => setRedeemCode(e.target.value.toUpperCase())}
              placeholder="VC-XXXXXX"
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2 text-xs font-mono font-bold text-amber-300 uppercase focus:outline-none focus:border-amber-500 text-center"
            />
          </div>
        </div>

        <button
          onClick={handleRedeem}
          className="w-full py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs transition flex items-center justify-center gap-1.5 shadow-md shadow-emerald-600/20"
        >
          <CheckCircle2 className="w-3.5 h-3.5" />
          <span>Aktifkan Akses Sekarang</span>
        </button>
      </div>

      {/* 3. Active Vouchers List */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-slate-300">Daftar Kode Voucher Aktif</span>
          <span className="text-[10px] text-slate-500">{vouchers.length} Terdaftar</span>
        </div>

        <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
          {vouchers.length > 0 ? (
            vouchers.map((v) => {
              const isUsed = !!v.redeemed_by;
              return (
                <div
                  key={v.code}
                  className={`p-3 rounded-2xl border flex items-center justify-between gap-3 ${
                    isUsed
                      ? 'bg-slate-950/40 border-slate-800/60 opacity-60'
                      : 'bg-slate-900/80 border-slate-800'
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <div className="p-2 rounded-xl bg-amber-500/10 text-amber-400 shrink-0">
                      <Ticket className="w-4 h-4" />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-black font-mono tracking-wider text-amber-300">
                          {v.code}
                        </span>
                        <span className={`px-2 py-0.2 rounded-full text-[9px] font-bold border ${
                          isUsed
                            ? 'bg-slate-800 text-slate-400 border-slate-700'
                            : 'bg-emerald-500/10 text-emerald-400 border-emerald-500/25'
                        }`}>
                          {isUsed ? 'Sudah Ditukar' : 'Tersedia'}
                        </span>
                      </div>
                      <span className="text-[10px] text-slate-400 flex items-center gap-1 mt-0.5">
                        <Clock className="w-3 h-3" />
                        {v.duration_minutes} Menit {isUsed ? `• ${v.redeemed_by}` : ''}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => handleCopy(v.code)}
                      className="p-2 text-slate-400 hover:text-white bg-slate-800/60 hover:bg-slate-800 rounded-xl transition"
                      title="Salin Kode"
                    >
                      <Copy className="w-3.5 h-3.5" />
                    </button>
                    <button
                      onClick={() => handleDelete(v.code)}
                      className="p-2 text-rose-400 hover:text-rose-300 bg-rose-500/10 hover:bg-rose-500/20 rounded-xl transition"
                      title="Hapus Voucher"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              );
            })
          ) : (
            <div className="text-center py-6 text-xs text-slate-500">
              Belum ada kode voucher dibuat. Buat satu di atas!
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}
