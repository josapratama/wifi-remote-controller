// frontend/src/components/modals/StepUpModal.jsx
import React, { useState } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { ShieldCheck, Lock } from 'lucide-react';
import { authApi } from '../../api/client';

export function StepUpModal() {
  const { activeModal, setActiveModal, pendingStepUp, setPendingStepUp, showToast } = useApp();
  const [password, setPassword] = useState('');
  const [totpCode, setTotpCode] = useState('');
  const [isVerifying, setIsVerifying] = useState(false);

  const isOpen = activeModal === 'stepUp';

  const handleVerify = async (e) => {
    e.preventDefault();
    if (!password) {
      showToast('Masukkan password admin!', 'amber');
      return;
    }

    setIsVerifying(true);
    try {
      showToast('Memverifikasi otoritas admin (Step-Up)...', 'info');
      await authApi.verifyStepUp(password, totpCode.trim());
      showToast('Otorisasi Step-Up berhasil! Berlaku selama 5 menit.', 'success');
      setActiveModal(null);
      setPassword('');
      setTotpCode('');

      if (pendingStepUp && typeof pendingStepUp === 'function') {
        const action = pendingStepUp;
        setPendingStepUp(null);
        setTimeout(() => action(), 100);
      }
    } catch (err) {
      showToast(`Verifikasi gagal: ${err.message}`, 'rose');
    } finally {
      setIsVerifying(false);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={() => {
        setActiveModal(null);
        setPendingStepUp(null);
      }}
      title="Konfirmasi Keamanan Admin (Step-Up)"
      subtitle="Verifikasi ulang akun Josa Pratama untuk menjalankan aksi konfigurasi sensitif"
      icon={<ShieldCheck className="w-5 h-5 text-amber-400" />}
      maxWidth="max-w-md"
    >
      <form onSubmit={handleVerify} className="space-y-4">
        <div className="p-3.5 rounded-2xl bg-amber-500/10 border border-amber-500/20 text-xs text-slate-300 leading-relaxed">
          <span className="font-bold text-amber-400 block mb-1">Perlindungan Kredensial Kritis</span>
          Aksi ini mengubah parameter kritis router (Reboot, SSID, Port Forwarding, DMZ, atau ONT LOID). Masukkan password akun admin Anda untuk melanjutkan.
        </div>

        <div>
          <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
            Password Admin Josa Pratama
          </label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••••••"
            autoFocus
            className="w-full bg-slate-950/80 border border-slate-800 rounded-xl px-3.5 py-2.5 text-xs text-white focus:outline-none focus:border-amber-500 font-mono"
          />
        </div>

        <div>
          <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
            Kode 2FA / TOTP (Opsional)
          </label>
          <input
            type="text"
            value={totpCode}
            onChange={(e) => setTotpCode(e.target.value)}
            placeholder="6 digit angka"
            className="w-full bg-slate-950/80 border border-slate-800 rounded-xl px-3.5 py-2.5 text-xs text-white focus:outline-none focus:border-amber-500 font-mono text-center"
          />
        </div>

        <button
          type="submit"
          disabled={isVerifying}
          className="w-full py-3 rounded-2xl bg-gradient-to-r from-amber-600 to-amber-500 hover:from-amber-500 hover:to-amber-400 text-white font-bold text-xs transition flex items-center justify-center gap-2 shadow-lg shadow-amber-600/30 active:scale-98"
        >
          <Lock className="w-4 h-4" />
          <span>{isVerifying ? 'Memverifikasi...' : 'Verifikasi & Lanjutkan Aksi'}</span>
        </button>
      </form>
    </Modal>
  );
}
